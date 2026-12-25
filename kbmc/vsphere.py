"""Pilote vSphere (pyVmomi) : tout ce qu'une BMC simulée fait réellement sur la VM liée.

Interface étroite utilisée par le moteur (kbmc.engine) : inventaire, alimentation, ordre de démarrage, lecteur CD
(média virtuel), dépôt d'une image sur un datastore, ticket de console WebMKS, port série réseau (SOL), questions
vSphere répondues automatiquement.

Garde-fou de périmètre : chaque hyperviseur déclaré porte un périmètre (préfixe de nom de VM, hôtes ESXi autorisés,
centres de données autorisés). Toute VM hors périmètre est refusée par `Vsphere.vm()`, quel que soit l'appelant.

Enseignements repris d'essais antérieurs sur vSphere 8 :
- une question vSphere en attente (verrou du lecteur CD par l'invité) gèle la VM : `repondre_questions()` y répond ;
- l'ordre de démarrage se règle par `bootOptions.bootOrder` (EFI et BIOS) ; en BIOS, `bios.bootOrder` est posé en
  plus (extraConfig), seul réglage pris en compte par certaines VM BIOS ;
- l'accès fichier HTTP (`/folder`) de vCenter sert à déposer l'image sur le datastore.
"""
from __future__ import annotations

import hashlib
import logging
import os
import socket
import ssl
import threading
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass, field

from pyVim.connect import Disconnect, SmartConnect
from pyVmomi import vim, vmodl

log = logging.getLogger('kbmc.vsphere')


class ErreurHyperviseur(Exception):
    pass


class HorsPerimetre(ErreurHyperviseur):
    pass


@dataclass
class Perimetre:
    prefixe: str = ''                       # préfixe obligatoire du nom de VM (vide : aucun contrôle de nom)
    hotes: list[str] = field(default_factory=list)          # noms d'hôtes ESXi autorisés (vide : tous)
    centres: list[str] = field(default_factory=list)        # centres de données autorisés (vide : tous)

    def verifier(self, nom: str, hote: str, centre: str) -> None:
        if self.prefixe and not nom.startswith(self.prefixe):
            raise HorsPerimetre(f'VM {nom} hors périmètre (préfixe {self.prefixe} exigé)')
        if self.hotes and hote not in self.hotes:
            raise HorsPerimetre(f'VM {nom} sur l\'hôte {hote}, hors périmètre ({", ".join(self.hotes)})')
        if self.centres and centre not in self.centres:
            raise HorsPerimetre(f'VM {nom} dans le centre {centre}, hors périmètre ({", ".join(self.centres)})')


def empreinte_tls(hote: str, port: int = 443, timeout: float = 10) -> str:
    """Empreinte SHA-256 (AA:BB:…) du certificat présenté par un serveur TLS."""
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    with socket.create_connection((hote, port), timeout=timeout) as s, ctx.wrap_socket(s, server_hostname=hote) as t:
        der = t.getpeercert(binary_form=True)
    h = hashlib.sha256(der).hexdigest().upper()
    return ':'.join(h[i:i + 2] for i in range(0, 64, 2))


def _contexte(empreinte: str | None) -> ssl.SSLContext:
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE         # l'empreinte épinglée est vérifiée à la connexion (verifier_empreinte)
    return ctx


def centre_de(o) -> vim.Datacenter:
    while o is not None and not isinstance(o, vim.Datacenter):
        o = o.parent
    return o


class Vsphere:
    """Une connexion à un vCenter (ou ESXi) déclaré, avec son périmètre."""

    def __init__(self, adresse: str, utilisateur: str, mdp: str, empreinte: str | None, perimetre: Perimetre,
                 port: int = 443):
        self.adresse, self.port, self.utilisateur, self._mdp = adresse, port, utilisateur, mdp
        self.empreinte = (empreinte or '').upper() or None
        self.perimetre = perimetre
        self._si = None
        self._verrou = threading.RLock()
        self._cache_vm: dict[str, tuple[float, vim.VirtualMachine]] = {}

    # ------------------------------------------------------------------ connexion
    def verifier_empreinte(self) -> str:
        try:
            e = empreinte_tls(self.adresse, self.port)
        except OSError as x:
            raise ErreurHyperviseur(f'{self.adresse}:{self.port} injoignable : {x}') from None
        if self.empreinte and e != self.empreinte:
            raise ErreurHyperviseur(f'empreinte TLS de {self.adresse} changée : {e} au lieu de {self.empreinte}')
        return e

    def si(self):
        with self._verrou:
            if self._si is not None:
                try:
                    if self._si.content.sessionManager.currentSession is not None:
                        return self._si
                except Exception:  # noqa: BLE001 — session expirée ou connexion coupée
                    pass
                self._si = None
            self.verifier_empreinte()
            try:
                self._si = SmartConnect(host=self.adresse, port=self.port, user=self.utilisateur, pwd=self._mdp,
                                        sslContext=_contexte(self.empreinte), connectionPoolTimeout=-1)
            except vim.fault.InvalidLogin:
                raise ErreurHyperviseur('identifiants vCenter refusés') from None
            except (OSError, vmodl.MethodFault) as e:
                raise ErreurHyperviseur(f'connexion à {self.adresse} impossible : {e}') from None
            return self._si

    def fermer(self):
        with self._verrou:
            if self._si is not None:
                try:
                    Disconnect(self._si)
                except Exception:  # noqa: BLE001
                    pass
                self._si = None

    def apropos(self) -> dict:
        a = self.si().content.about
        return {'nom': a.fullName, 'version': a.version, 'build': a.build, 'type': a.apiType}

    def privileges_manquants(self) -> list[str]:
        """Privilèges requis par kbmc absents du compte, à la racine de l'inventaire."""
        c = self.si().content
        requis = REQUIRED_PRIVILEGES
        try:
            r = c.authorizationManager.HasPrivilegeOnEntity(c.rootFolder, c.sessionManager.currentSession.key,
                                                            requis)
        except vmodl.MethodFault:
            return []
        return [p for p, ok in zip(requis, r) if not ok]

    # ------------------------------------------------------------------ inventaire
    def _vue(self, types):
        c = self.si().content
        v = c.viewManager.CreateContainerView(c.rootFolder, types, True)
        try:
            return list(v.view)
        finally:
            v.Destroy()

    def arbre(self) -> list[dict]:
        """VM du périmètre, rangées par centre de données / hôte (assistant « VM de l'inventaire »)."""
        out = []
        for vm in self._vue([vim.VirtualMachine]):
            try:
                cfg = vm.config
                if cfg is None or cfg.template:
                    continue
                h = vm.runtime.host
                dc = centre_de(vm)
                self.perimetre.verifier(vm.name, h.name if h else '', dc.name if dc else '')
            except HorsPerimetre:
                continue
            except vmodl.fault.ManagedObjectNotFound:
                continue
            out.append(self._resume(vm))
        return sorted(out, key=lambda x: (x['centre'], x['hote'], x['nom']))

    def _resume(self, vm) -> dict:
        cfg = vm.config
        h = vm.runtime.host
        dc = centre_de(vm)
        cd = cdrom(vm)
        return {'moid': vm._moId, 'nom': vm.name, 'centre': dc.name if dc else '', 'hote': h.name if h else '',
                'alimentation': vm.runtime.powerState, 'firmware': cfg.firmware, 'vcpu': cfg.hardware.numCPU,
                'memoire_mo': cfg.hardware.memoryMB, 'uuid': cfg.uuid, 'invite': cfg.guestFullName,
                'cd': cd is not None, 'outils': vm.guest.toolsRunningStatus if vm.guest else None,
                'serie': any(isinstance(d, vim.vm.device.VirtualSerialPort) for d in cfg.hardware.device)}

    def vm(self, nom: str) -> vim.VirtualMachine:
        """VM par nom, contrôlée par le périmètre (cache 60 s)."""
        with self._verrou:
            t, v = self._cache_vm.get(nom, (0, None))
            if v is not None and time.time() - t < 60:
                try:
                    if v.name == nom:
                        self._controler(v)
                        return v
                except vmodl.fault.ManagedObjectNotFound:
                    pass
            for v in self._vue([vim.VirtualMachine]):
                try:
                    if v.name == nom:
                        self._controler(v)
                        self._cache_vm[nom] = (time.time(), v)
                        return v
                except vmodl.fault.ManagedObjectNotFound:
                    continue
        raise ErreurHyperviseur(f'VM {nom} introuvable')

    def _controler(self, v):
        h = v.runtime.host
        dc = centre_de(v)
        self.perimetre.verifier(v.name, h.name if h else '', dc.name if dc else '')

    def materiel(self, nom: str) -> dict:
        """Valeurs réelles de la VM : processeurs, mémoire, disques (UUID → NAA), cartes (MAC, lien), UUID BIOS."""
        v = self.vm(nom)
        cfg = v.config
        disques, cartes = [], []
        for d in cfg.hardware.device:
            if isinstance(d, vim.vm.device.VirtualDisk):
                u = (getattr(d.backing, 'uuid', '') or '').replace('-', '').replace(' ', '').upper()
                disques.append({'cle': d.key, 'unite': d.unitNumber, 'controleur': d.controllerKey,
                                'octets': int(d.capacityInBytes or d.capacityInKB * 1024), 'uuid': u,
                                'nom': d.deviceInfo.label})
            elif isinstance(d, vim.vm.device.VirtualEthernetCard):
                cartes.append({'cle': d.key, 'mac': (d.macAddress or '').lower(), 'nom': d.deviceInfo.label,
                               'connecte': bool(d.connectable and d.connectable.connected),
                               'reseau': getattr(d.deviceInfo, 'summary', '')})
        return {'uuid': cfg.uuid, 'firmware': cfg.firmware, 'vcpu': cfg.hardware.numCPU,
                'coeurs_par_socket': cfg.hardware.numCoresPerSocket or 1, 'memoire_mo': cfg.hardware.memoryMB,
                'disques': disques, 'cartes': cartes, 'alimentation': v.runtime.powerState,
                'outils': v.guest.toolsRunningStatus if v.guest else None,
                'secure_boot': bool(cfg.bootOptions and cfg.bootOptions.efiSecureBootEnabled),
                'hote': v.runtime.host.name if v.runtime.host else ''}

    # ------------------------------------------------------------------ alimentation
    def etat(self, nom: str) -> str:
        """poweredOn | poweredOff | suspended"""
        return str(self.vm(nom).runtime.powerState)

    def _tache(self, t, delai: float = 600):
        fin = time.time() + delai
        while t.info.state in (vim.TaskInfo.State.queued, vim.TaskInfo.State.running):
            if time.time() > fin:
                raise ErreurHyperviseur(f'tâche vSphere trop longue : {t.info.descriptionId}')
            time.sleep(0.3)
        if t.info.state != vim.TaskInfo.State.success:
            m = getattr(t.info.error, 'msg', None) or str(t.info.error)
            raise ErreurHyperviseur(m)
        return t.info.result

    def allumer(self, nom: str):
        v = self.vm(nom)
        if v.runtime.powerState != 'poweredOn':
            self._tache(v.PowerOnVM_Task())

    def eteindre(self, nom: str):
        v = self.vm(nom)
        if v.runtime.powerState == 'poweredOn':
            self._tache(v.PowerOffVM_Task())

    def reinitialiser(self, nom: str):
        v = self.vm(nom)
        if v.runtime.powerState == 'poweredOn':
            self._tache(v.ResetVM_Task())
        else:
            self._tache(v.PowerOnVM_Task())

    def arret_propre(self, nom: str) -> str:
        """Arrêt par l'invité (VMware Tools) ; sans outils, signal ACPI impossible par l'API : erreur explicite."""
        v = self.vm(nom)
        if v.runtime.powerState != 'poweredOn':
            return 'deja'
        try:
            v.ShutdownGuest()
            return 'invite'
        except vim.fault.ToolsUnavailable:
            raise ErreurHyperviseur('arrêt propre impossible : VMware Tools absents de l\'invité') from None

    def redemarrage_propre(self, nom: str) -> str:
        v = self.vm(nom)
        if v.runtime.powerState != 'poweredOn':
            self._tache(v.PowerOnVM_Task())
            return 'allumage'
        try:
            v.RebootGuest()
            return 'invite'
        except vim.fault.ToolsUnavailable:
            raise ErreurHyperviseur('redémarrage propre impossible : VMware Tools absents de l\'invité') from None

    # ------------------------------------------------------------------ démarrage
    def ordre_demarrage(self, nom: str, premier: str | None):
        """premier : 'cd' | 'disque' | 'reseau' | None (disque, puis CD, puis réseau)."""
        v = self.vm(nom)
        cfg = v.config
        disques = [d.key for d in cfg.hardware.device if isinstance(d, vim.vm.device.VirtualDisk)]
        cartes = [d.key for d in cfg.hardware.device if isinstance(d, vim.vm.device.VirtualEthernetCard)]
        b = vim.vm.BootOptions
        el = {'disque': [b.BootableDiskDevice(deviceKey=k) for k in disques[:1]],
              'cd': [b.BootableCdromDevice()],
              'reseau': [b.BootableEthernetDevice(deviceKey=k) for k in cartes[:1]]}
        ordre_noms = {'cd': ['cd', 'disque', 'reseau'], 'reseau': ['reseau', 'disque', 'cd'],
                      'disque': ['disque', 'cd', 'reseau'], None: ['disque', 'cd', 'reseau']}[premier]
        ordre = [x for n in ordre_noms for x in el[n]]
        spec = vim.vm.ConfigSpec(bootOptions=vim.vm.BootOptions(bootOrder=ordre))
        if cfg.firmware == 'bios':
            bios = {'cd': 'cdrom', 'disque': 'hdd', 'reseau': 'ethernet0'}
            spec.extraConfig = [vim.option.OptionValue(key='bios.bootOrder',
                                                       value=','.join(bios[n] for n in ordre_noms))]
        self._tache(v.ReconfigVM_Task(spec))

    def entrer_setup(self, nom: str, oui: bool):
        """Entrée dans le setup du firmware au prochain démarrage (cible BiosSetup)."""
        v = self.vm(nom)
        self._tache(v.ReconfigVM_Task(vim.vm.ConfigSpec(bootOptions=vim.vm.BootOptions(enterBIOSSetup=oui))))

    def mode_firmware(self, nom: str, mode: str):
        """'efi' | 'bios' : VM éteinte seulement."""
        v = self.vm(nom)
        if v.config.firmware == mode:
            return
        if v.runtime.powerState != 'poweredOff':
            raise ErreurHyperviseur('changement UEFI / BIOS : la VM doit être éteinte')
        self._tache(v.ReconfigVM_Task(vim.vm.ConfigSpec(firmware=mode)))

    # ------------------------------------------------------------------ média virtuel
    def datastores(self, nom_vm: str | None = None) -> list[dict]:
        out = []
        if nom_vm:
            source = self.vm(nom_vm).runtime.host.datastore
        elif self.perimetre.hotes:
            source = {d._moId: d for h in self._vue([vim.HostSystem]) if h.name in self.perimetre.hotes
                      for d in h.datastore}.values()
        else:
            source = self._vue([vim.Datastore])
        for d in source:
            s = d.summary
            out.append({'nom': s.name, 'libre': s.freeSpace, 'capacite': s.capacity, 'type': s.type,
                        'accessible': s.accessible})
        return sorted(out, key=lambda x: x['nom'])

    def _datastore(self, vm, nom: str) -> vim.Datastore:
        for d in vm.runtime.host.datastore:
            if d.name == nom:
                return d
        raise ErreurHyperviseur(f'datastore {nom} non monté sur l\'hôte de la VM')

    def fichier_existe(self, nom_vm: str, datastore: str, chemin: str) -> int | None:
        """Taille du fichier [datastore] chemin, ou None s'il n'existe pas."""
        v = self.vm(nom_vm)
        ds = self._datastore(v, datastore)
        dossier, fichier = chemin.rsplit('/', 1) if '/' in chemin else ('', chemin)
        sp = vim.host.DatastoreBrowser.SearchSpec(matchPattern=[fichier],
                                                  details=vim.host.DatastoreBrowser.FileInfo.Details(fileSize=True))
        try:
            r = self._tache(ds.browser.SearchDatastore_Task(f'[{datastore}] {dossier}', sp), 120)
        except ErreurHyperviseur:
            return None
        for f in r.file or []:
            if f.path == fichier:
                return int(f.fileSize or 0)
        return None

    def deposer(self, nom_vm: str, datastore: str, chemin: str, source: str, progression=None):
        """Dépose le fichier local `source` en [datastore] chemin (accès fichier HTTP de vCenter, session courante)."""
        v = self.vm(nom_vm)
        ds = self._datastore(v, datastore)
        dc = centre_de(v)
        c = self.si()
        dossier = chemin.rsplit('/', 1)[0] if '/' in chemin else ''
        if dossier:
            try:
                c.content.fileManager.MakeDirectory(name=f'[{datastore}] {dossier}', datacenter=dc,
                                                    createParentDirectories=True)
            except vim.fault.FileAlreadyExists:
                pass
        q = urllib.parse.urlencode({'dcPath': dc.name, 'dsName': ds.name})
        url = f'https://{self.adresse}:{self.port}/folder/{urllib.parse.quote(chemin)}?{q}'
        taille = os.path.getsize(source)

        class Lecteur:
            def __init__(self, f):
                self.f, self.lu = f, 0

            def read(self, n=-1):
                b = self.f.read(1 << 20 if n is None or n < 0 else min(n, 1 << 20))
                self.lu += len(b)
                if progression:
                    progression(self.lu, taille)
                return b

        with open(source, 'rb') as fh:
            req = urllib.request.Request(url, data=Lecteur(fh), method='PUT', headers={
                'Cookie': c._stub.cookie, 'Content-Type': 'application/octet-stream', 'Content-Length': str(taille)})
            with urllib.request.urlopen(req, context=_contexte(self.empreinte), timeout=7200) as r:
                r.read()
        if self.fichier_existe(nom_vm, datastore, chemin) != taille:
            raise ErreurHyperviseur(f'dépôt de {chemin} incomplet sur {datastore}')

    def supprimer_fichier(self, nom_vm: str, datastore: str, chemin: str):
        v = self.vm(nom_vm)
        self._tache(self.si().content.fileManager.DeleteDatastoreFile_Task(name=f'[{datastore}] {chemin}',
                                                                           datacenter=centre_de(v)))

    def monter_iso(self, nom_vm: str, chemin_ds: str):
        """Monte l'image [datastore] chemin sur le premier lecteur CD, connecté et connecté au démarrage."""
        v = self.vm(nom_vm)
        cd = cdrom(v)
        if cd is None:
            raise ErreurHyperviseur('la VM n\'a pas de lecteur CD/DVD')
        cd.backing = vim.vm.device.VirtualCdrom.IsoBackingInfo(fileName=chemin_ds)
        on = v.runtime.powerState == 'poweredOn'
        cd.connectable = vim.vm.device.VirtualDevice.ConnectInfo(startConnected=True, connected=on,
                                                                 allowGuestControl=True)
        self._tache(v.ReconfigVM_Task(vim.vm.ConfigSpec(deviceChange=[
            vim.vm.device.VirtualDeviceSpec(operation='edit', device=cd)])))

    def demonter_iso(self, nom_vm: str):
        v = self.vm(nom_vm)
        cd = cdrom(v)
        if cd is None or not isinstance(cd.backing, vim.vm.device.VirtualCdrom.IsoBackingInfo):
            return
        cd.backing = vim.vm.device.VirtualCdrom.RemotePassthroughBackingInfo(deviceName='', exclusive=False)
        cd.connectable = vim.vm.device.VirtualDevice.ConnectInfo(startConnected=False, connected=False,
                                                                 allowGuestControl=True)
        t = v.ReconfigVM_Task(vim.vm.ConfigSpec(deviceChange=[
            vim.vm.device.VirtualDeviceSpec(operation='edit', device=cd)]))
        # l'invité peut verrouiller le lecteur : vSphere pose alors une question qui bloque la tâche
        fin = time.time() + 120
        while t.info.state in (vim.TaskInfo.State.queued, vim.TaskInfo.State.running) and time.time() < fin:
            self.repondre_question(v)
            time.sleep(0.5)
        self._tache(t, 30)

    def iso_montee(self, nom_vm: str) -> str | None:
        cd = cdrom(self.vm(nom_vm))
        if cd is not None and isinstance(cd.backing, vim.vm.device.VirtualCdrom.IsoBackingInfo):
            return cd.backing.fileName
        return None

    def repondre_question(self, v) -> str | None:
        """Répond à une question vSphere en attente (choix « Oui » / « Override » / premier choix)."""
        try:
            q = v.runtime.question
        except vmodl.fault.ManagedObjectNotFound:
            return None
        if not q:
            return None
        choix = q.choice.choiceInfo[0].key
        for ci in q.choice.choiceInfo:
            lab = (ci.label or '').lower()
            if 'yes' in lab or 'oui' in lab or 'override' in lab or 'remplacer' in lab:
                choix = ci.key
                break
        v.AnswerVM(q.id, str(choix))
        log.info('question vSphere répondue : %s → %s', (q.text or '')[:80], choix)
        return q.text

    # ------------------------------------------------------------------ console et port série
    def ticket_console(self, nom_vm: str) -> dict:
        """Ticket WebMKS : relais wss://<hôte>:<port>/ticket/<ticket>."""
        v = self.vm(nom_vm)
        if v.runtime.powerState != 'poweredOn':
            raise ErreurHyperviseur('console indisponible : serveur éteint')
        t = v.AcquireTicket('webmks')
        return {'hote': t.host or v.runtime.host.name, 'port': t.port or 443, 'ticket': t.ticket,
                'empreinte': (t.sslThumbprint or '').upper()}

    def capture_ecran(self, nom_vm: str) -> bytes:
        """Capture PNG de l'écran de la VM (CreateScreenshot_Task puis lecture du fichier par /folder)."""
        v = self.vm(nom_vm)
        r = self._tache(v.CreateScreenshot_Task(), 60)        # « [ds] dossier/vm-1.png »
        ds, rel = r[1:].split('] ', 1)
        dc = centre_de(v)
        q = urllib.parse.urlencode({'dcPath': dc.name, 'dsName': ds})
        url = f'https://{self.adresse}:{self.port}/folder/{urllib.parse.quote(rel)}?{q}'
        req = urllib.request.Request(url, headers={'Cookie': self.si()._stub.cookie})
        with urllib.request.urlopen(req, context=_contexte(self.empreinte), timeout=60) as rep:
            png = rep.read()
        try:
            self.supprimer_fichier(nom_vm, ds, rel)
        except ErreurHyperviseur:
            pass
        return png

    def port_serie(self, nom_vm: str, port_tcp: int) -> str:
        """Port série réseau en mode serveur (tcp://:port sur l'hôte ESXi) ; ajouté seulement VM éteinte.
        Rend l'URI effective. Requiert la règle de pare-feu ESXi « remoteSerialPort »."""
        v = self.vm(nom_vm)
        uri = f'tcp://:{port_tcp}'
        for d in v.config.hardware.device:
            if isinstance(d, vim.vm.device.VirtualSerialPort) and \
                    isinstance(d.backing, vim.vm.device.VirtualSerialPort.URIBackingInfo):
                return d.backing.serviceURI
        if v.runtime.powerState != 'poweredOff':
            raise ErreurHyperviseur('ajout du port série (SOL) : la VM doit être éteinte')
        sp = vim.vm.device.VirtualSerialPort(
            key=-1, yieldOnPoll=True,
            backing=vim.vm.device.VirtualSerialPort.URIBackingInfo(serviceURI=uri, direction='server'),
            connectable=vim.vm.device.VirtualDevice.ConnectInfo(startConnected=True, connected=False,
                                                                allowGuestControl=True))
        self._tache(v.ReconfigVM_Task(vim.vm.ConfigSpec(deviceChange=[
            vim.vm.device.VirtualDeviceSpec(operation='add', device=sp)])))
        return uri

    def hote_serie(self, nom_vm: str) -> tuple[str, int] | None:
        v = self.vm(nom_vm)
        for d in v.config.hardware.device:
            if isinstance(d, vim.vm.device.VirtualSerialPort) and \
                    isinstance(d.backing, vim.vm.device.VirtualSerialPort.URIBackingInfo):
                port = int(d.backing.serviceURI.rsplit(':', 1)[1])
                return v.runtime.host.name, port
        return None

    def regle_serie_active(self, nom_vm: str) -> bool:
        h = self.vm(nom_vm).runtime.host
        for r in h.configManager.firewallSystem.firewallInfo.ruleset:
            if r.key == 'remoteSerialPort':
                return bool(r.enabled)
        return False


REQUIRED_PRIVILEGES = [
    'VirtualMachine.Interact.PowerOn', 'VirtualMachine.Interact.PowerOff', 'VirtualMachine.Interact.Reset',
    'VirtualMachine.Interact.ConsoleInteract', 'VirtualMachine.Interact.DeviceConnection',
    'VirtualMachine.Interact.SetCDMedia', 'VirtualMachine.Interact.AnswerQuestion',
    'VirtualMachine.Interact.CreateScreenshot', 'VirtualMachine.Config.Settings',
    'VirtualMachine.Config.AddRemoveDevice', 'VirtualMachine.Config.EditDevice',
    'Datastore.FileManagement', 'Datastore.Browse',
]


def cdrom(v) -> vim.vm.device.VirtualCdrom | None:
    return next((d for d in v.config.hardware.device if isinstance(d, vim.vm.device.VirtualCdrom)), None)
