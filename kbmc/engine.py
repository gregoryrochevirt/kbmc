"""Moteur de kbmc : l'appliance (configuration, secrets, hyperviseurs) et chaque serveur simulé (état de sa BMC).

Le modèle d'un serveur simulé est unique : l'interface web de la BMC, Redfish, racadm (SSH) et IPMI lisent et
écrivent les mêmes objets (`ServeurSimule`), et chaque geste est exécuté réellement sur la VM liée par le pilote
d'hyperviseur.
"""
from __future__ import annotations

import copy
import datetime as dt
import json
import logging
import os
import secrets
import threading
import time
import uuid

from . import configfile as cf
from . import crypto, media, personas, store
from .messages import traduire
from .vsphere import ErreurHyperviseur, Perimetre, Vsphere

log = logging.getLogger('kbmc.engine')


def maintenant_iso(t: float | None = None) -> str:
    return dt.datetime.fromtimestamp(t if t is not None else time.time()).astimezone().replace(
        microsecond=0).isoformat()


class ErreurBmc(Exception):
    """Erreur fonctionnelle d'une BMC simulée : code HTTP, identifiant de message de la personnalité."""

    def __init__(self, message: str, msgid: str = 'Base.1.12.GeneralError', statut: int = 400,
                 args: list | None = None):
        super().__init__(message)
        # message_source : texte d'origine (traduit selon l'interface d'administration) ; message : version anglaise,
        # seule exposée par Redfish, racadm et IPMI (les erreurs internes de l'appliance sont rédigées en français).
        self.message_source = message
        self.message, self.msgid, self.statut, self.args_msg = traduire(message, 'en'), msgid, statut, args or []


# ============================================================================================ serveur simulé
CIBLES_DEMARRAGE = ('None', 'Pxe', 'Floppy', 'Cd', 'Hdd', 'BiosSetup', 'Utilities', 'UefiTarget', 'SDCard',
                    'UefiHttp')
RESET_TYPES = ('On', 'ForceOff', 'ForceRestart', 'GracefulRestart', 'GracefulShutdown', 'PushPowerButton', 'Nmi',
               'PowerCycle')
DELAI_DEMARRAGE_UNIQUE = float(os.environ.get('KBMC_DELAI_DEMARRAGE_UNIQUE', '45'))   # s après la mise sous tension


def etat_initial() -> dict:
    return {
        'boot': {'target': 'None', 'enabled': 'Disabled', 'mode': 'UEFI', 'uefi_target': None},
        'vmedia': {'1': vide_media(), '2': vide_media()},
        'bios_pending': {}, 'bios': {}, 'attributs': {}, 'notes': [], 'derniere_mise_sous_tension': None,
        'compteur_jobs': 0, 'alimentation_vue': None, 'cert_regenere': None,
    }


def vide_media() -> dict:
    return {'image': None, 'inserted': False, 'etat': 'deconnecte', 'erreur': None, 'protocole': None,
            'sha256': None, 'progression': None, 'user': None, 'connected_via': 'NotConnected', 'cible': None}


class ServeurSimule:
    def __init__(self, app: 'Appliance', cfg: cf.Bmc):
        self.app = app
        self.cfg = cfg
        self.id = cfg.id
        self._verrou = threading.RLock()
        self._media_pret = threading.Event()
        self._media_pret.set()
        self._cache_alim: tuple[float, str] = (0, '')
        self._post_gen: int | None = None         # réglage de démarrage unique dont le POST simulé est en cours
        self._fin_post = 0.0
        self._cache_hw: tuple[float, dict | None] = (0, None)
        self.sessions: dict[str, dict] = {}          # jeton → {user, cree, vu, id}
        self.uuid_service = str(uuid.uuid5(uuid.NAMESPACE_URL, f'kbmc:{cfg.id}:{cfg.service_tag}'))
        e = store.q('SELECT json FROM etat WHERE bmc=?', (cfg.id,))
        self.etat = json.loads(e[0]['json']) if e else etat_initial()
        for k, v in etat_initial().items():
            self.etat.setdefault(k, v)
        for s in ('1', '2'):
            if self.etat['vmedia'][s].get('etat') in ('telechargement', 'depot', 'montage'):
                self.etat['vmedia'][s] = vide_media()       # transfert interrompu par un redémarrage de l'appliance
        self.sauver()

    # ---------------------------------------------------------------- outils
    @property
    def persona(self) -> personas.Persona:
        return personas.get(self.cfg.solution)

    @property
    def fam(self):
        """Module de la famille (kbmc.personas.dell | hpe | lenovo) : BIOS, messages, attributs."""
        import importlib
        return importlib.import_module(f'kbmc.personas.{self.persona.famille}')

    def erreur(self, cle: str, *args, statut: int | None = None) -> ErreurBmc:
        """Erreur fonctionnelle rédigée comme la solution simulée (identifiant et texte de la famille)."""
        msgid, texte, st = self.fam.MSG[cle]
        return ErreurBmc(texte.format(*args, p=self.persona), msgid, statut or st)

    @property
    def hyp(self) -> Vsphere:
        return self.app.hyperviseur(self.cfg.vm.hypervisor)

    @property
    def vm(self) -> str:
        return self.cfg.vm.name

    @property
    def ip(self) -> str:
        return self.cfg.network.address.split('/')[0]

    def sauver(self):
        with self._verrou:
            store.x('INSERT INTO etat(bmc, json) VALUES(?,?) ON CONFLICT(bmc) DO UPDATE SET json=excluded.json',
                    (self.id, json.dumps(self.etat)))

    def licence_media(self) -> bool:
        return self.cfg.license in self.persona.licences_media

    def comptes(self) -> list[cf.BmcAccount]:
        return list(self.cfg.accounts)

    def mot_de_passe(self, utilisateur: str) -> str | None:
        return self.app.secrets.bmc_passwords.get(self.id, {}).get(utilisateur)

    def authentifier(self, utilisateur: str, mdp: str) -> cf.BmcAccount | None:
        for a in self.cfg.accounts:
            if a.enabled and a.username == utilisateur and a.role != 'None':
                attendu = self.mot_de_passe(utilisateur)
                if attendu is not None and secrets.compare_digest(attendu.encode(), (mdp or '').encode()):
                    return a
        return None

    # ---------------------------------------------------------------- journaux
    def journal(self, type_: str, msgid: str, message: str, severite: str = 'Informational',
                categorie: str = 'Audit', agent: str = ''):
        store.x('INSERT INTO journal(bmc, type, ts, severite, msgid, message, categorie, agent) '
                'VALUES(?,?,?,?,?,?,?,?)', (self.id, type_, time.time(), severite, msgid, message, categorie, agent))

    def lc(self, msgid: str, message: str, severite: str = 'Informational', categorie: str = 'Audit',
           agent: str = ''):
        self.journal('lc', msgid, message, severite, categorie, agent)

    def sel(self, msgid: str, message: str, severite: str = 'Informational'):
        self.journal('sel', msgid, message, severite, 'System Health')
        self.journal('lc', msgid, message, severite, 'System Health')

    def entrees(self, type_: str, limite: int = 500, depuis: int = 0) -> list[dict]:
        return store.q('SELECT * FROM journal WHERE bmc=? AND type=? AND id>? ORDER BY id DESC LIMIT ?',
                       (self.id, type_, depuis, limite))

    def effacer_sel(self, agent: str):
        store.x("DELETE FROM journal WHERE bmc=? AND type='sel'", (self.id,))
        self.lc('SEL9901', 'The System Event Log was cleared.', categorie='Audit', agent=agent)

    # ---------------------------------------------------------------- matériel (valeurs réelles de la VM)
    def materiel(self, frais: bool = False) -> dict:
        t, hw = self._cache_hw
        if hw is None or frais or time.time() - t > 30:
            try:
                hw = self.hyp.materiel(self.vm)
            except ErreurHyperviseur as e:
                if hw is None:
                    raise ErreurBmc(f'serveur injoignable : {e}', 'Base.1.12.InternalError', 503) from None
                return hw
            self._cache_hw = (time.time(), hw)
        return hw

    # ---------------------------------------------------------------- alimentation
    def alimentation(self) -> str:
        """'On' | 'Off' (état réel de la VM, mis en cache 2 s)."""
        t, v = self._cache_alim
        if v and time.time() - t < 2:
            return v
        try:
            s = self.hyp.etat(self.vm)
        except ErreurHyperviseur as e:
            if v:
                return v
            raise ErreurBmc(f'serveur injoignable : {e}', 'Base.1.12.InternalError', 503) from None
        v = 'On' if s == 'poweredOn' else 'Off'
        self._cache_alim = (time.time(), v)
        return v

    def _invalider(self):
        self._cache_alim = (0, '')

    def reset(self, type_: str, agent: str = '') -> str:
        """Exécute un ResetType Redfish (ou son équivalent racadm / IPMI / interface) sur la VM. Rend le geste fait."""
        if type_ not in RESET_TYPES:
            raise ErreurBmc(f'The value {type_} for the parameter ResetType is not supported.',
                            'Base.1.12.ActionParameterValueNotInList', 400, [type_, 'ResetType'])
        # une mise sous tension attend la fin d'un montage de média en cours (l'image doit être là au POST)
        if type_ in ('On', 'PushPowerButton', 'ForceRestart', 'GracefulRestart', 'PowerCycle'):
            self._media_pret.wait(7200)
        etat = self.alimentation()
        h = self.hyp
        fait = 'rien'
        try:
            if type_ == 'On':
                if etat == 'On':
                    raise self.erreur('deja_on')
                h.allumer(self.vm)
                fait = 'allumage'
            elif type_ == 'ForceOff':
                if etat == 'Off':
                    raise self.erreur('deja_off')
                h.eteindre(self.vm)
                fait = 'arret'
            elif type_ == 'GracefulShutdown':
                if etat == 'Off':
                    raise self.erreur('deja_off')
                h.arret_propre(self.vm)
                fait = 'arret_propre'
            elif type_ == 'PushPowerButton':
                if etat == 'Off':
                    h.allumer(self.vm)
                    fait = 'allumage'
                else:
                    h.arret_propre(self.vm)
                    fait = 'arret_propre'
            elif type_ in ('ForceRestart', 'PowerCycle'):
                if etat == 'Off':
                    h.allumer(self.vm)
                    fait = 'allumage'
                elif type_ == 'PowerCycle':
                    h.eteindre(self.vm)
                    time.sleep(1)
                    h.allumer(self.vm)
                    fait = 'cycle'
                else:
                    h.reinitialiser(self.vm)
                    fait = 'reinit'
            elif type_ == 'GracefulRestart':
                fait = h.redemarrage_propre(self.vm)
            elif type_ == 'Nmi':
                if etat == 'Off':
                    raise self.erreur('eteint')
                fait = 'nmi'
                self.sel('SYS1004', 'A non-maskable interrupt was sent to the system (simulated).', 'Warning')
        except ErreurHyperviseur as e:
            raise ErreurBmc(str(e), 'Base.1.12.InternalError', 500) from None
        self._invalider()
        if fait in ('allumage', 'reinit', 'cycle'):
            self._apres_demarrage(fait)
        msg = {'allumage': 'Server power on operation successful', 'arret': 'Server power off operation successful',
               'arret_propre': 'Server graceful shutdown operation initiated', 'reinit': 'Server reset operation successful',
               'cycle': 'Server power cycle operation successful', 'invite': 'Server graceful restart initiated',
               'nmi': 'NMI operation initiated', 'rien': 'No action required'}.get(fait, fait)
        self.lc('SYS1003', f'{msg} ({type_}).', categorie='Audit', agent=agent)
        return fait

    def _apres_demarrage(self, fait: str):
        """Démarrage effectif : le démarrage unique est consommé (l'ordre lu au POST est remis à l'état persistant)."""
        self.etat['derniere_mise_sous_tension'] = time.time()
        b = self.etat['boot']
        if b['enabled'] == 'Once':
            # Comme une vraie BMC, le démarrage unique reste « Once » pendant le POST et n'est consommé qu'à sa fin. Le
            # firmware EFI de la VM lit l'ordre de démarrage après le POST, pas à la mise sous tension : l'ordre
            # persistant est remis à la fin de ce POST simulé (sinon la VM démarre sur son disque dès qu'un OS y est
            # installé).
            gen = b.get('gen', 0)
            if self._post_gen == gen:
                return                        # POST déjà en cours pour ce réglage
            self._post_gen = gen
            self._fin_post = time.time() + DELAI_DEMARRAGE_UNIQUE
            t = threading.Timer(DELAI_DEMARRAGE_UNIQUE, self._consommer_demarrage_unique, (gen,))
            t.daemon = True
            t.start()
        self.appliquer_bios_en_attente()
        self.avancer_jobs()
        self.sauver()

    def en_post(self) -> bool:
        """Vrai pendant le POST simulé qui suit une mise sous tension avec un démarrage unique."""
        return time.time() < self._fin_post

    def _consommer_demarrage_unique(self, gen: int):
        """Fin du POST simulé : le démarrage unique est consommé et l'ordre persistant remis sur la VM."""
        b = self.etat['boot']
        self._post_gen = None
        self._fin_post = 0.0
        if b.get('gen', 0) != gen or b['enabled'] != 'Once':
            return                            # nouveau réglage entre-temps : il garde son ordre
        cible = b['target']
        b['enabled'], b['target'] = 'Disabled', 'None'
        self.attr_set_interne('ServerBoot.1.BootOnce', 'Disabled')
        self.attr_set_interne('ServerBoot.1.FirstBootDevice', 'Normal')
        try:
            self.hyp.ordre_demarrage(self.vm, None)
            if cible == 'BiosSetup':
                self.hyp.entrer_setup(self.vm, False)
        except ErreurHyperviseur as e:
            log.warning('%s : remise de l\'ordre de démarrage impossible : %s', self.id, e)
        try:
            self.sauver()
        except Exception as e:  # noqa: BLE001 — BMC supprimée ou appliance arrêtée pendant le POST
            log.warning('%s : état non enregistré en fin de POST : %s', self.id, e)

    # ---------------------------------------------------------------- démarrage
    def regler_demarrage(self, cible: str | None, active: str | None, mode: str | None = None,
                         agent: str = ''):
        """BootSourceOverrideTarget / Enabled / Mode (Redfish), FirstBootDevice / BootOnce (racadm), bootdev (IPMI)."""
        b = self.etat['boot']
        cible = cible if cible is not None else b['target']
        active = active if active is not None else (b['enabled'] if cible == b['target'] else 'Once')
        if cible not in CIBLES_DEMARRAGE:
            raise ErreurBmc(f'The value {cible} for the property BootSourceOverrideTarget is not in the list of '
                            f'acceptable values.', 'Base.1.12.PropertyValueNotInList', 400,
                            [cible, 'BootSourceOverrideTarget'])
        if active not in ('Once', 'Continuous', 'Disabled'):
            raise ErreurBmc(f'The value {active} for the property BootSourceOverrideEnabled is not in the list of '
                            f'acceptable values.', 'Base.1.12.PropertyValueNotInList', 400,
                            [active, 'BootSourceOverrideEnabled'])
        if mode is not None:
            if mode not in ('UEFI', 'Legacy'):
                raise ErreurBmc(f'The value {mode} for the property BootSourceOverrideMode is not in the list of '
                                f'acceptable values.', 'Base.1.12.PropertyValueNotInList', 400,
                                [mode, 'BootSourceOverrideMode'])
            self.regler_bios({'BootMode': 'Uefi' if mode == 'UEFI' else 'Bios'}, agent, appliquer_si_eteint=True)
        if cible in ('Floppy', 'Utilities', 'SDCard', 'UefiHttp', 'UefiTarget') and active != 'Disabled':
            raise self.erreur('source_absente', cible)
        premier = {'Pxe': 'reseau', 'Cd': 'cd', 'Hdd': 'disque', 'BiosSetup': None, 'None': None}[cible]
        if active == 'Disabled' or cible == 'None':
            cible, active, premier = 'None', 'Disabled', None
        try:
            self.hyp.ordre_demarrage(self.vm, premier)
            self.hyp.entrer_setup(self.vm, cible == 'BiosSetup')
        except ErreurHyperviseur as e:
            raise ErreurBmc(str(e), 'Base.1.12.InternalError', 500) from None
        b['target'], b['enabled'] = cible, active
        b['gen'] = b.get('gen', 0) + 1
        fbd = {'None': 'Normal', 'Pxe': 'PXE', 'Cd': 'VCD-DVD', 'Hdd': 'HDD', 'BiosSetup': 'BIOS'}[cible]
        self.attr_set_interne('ServerBoot.1.FirstBootDevice', fbd)
        self.attr_set_interne('ServerBoot.1.BootOnce', 'Enabled' if active == 'Once' else 'Disabled')
        self.sauver()
        self.lc('SYS1001', f'Next boot device set to {fbd} ({active}).', categorie='Configuration', agent=agent)

    def mode_demarrage(self) -> str:
        try:
            fw = self.materiel()['firmware']
        except ErreurBmc:
            fw = 'efi'
        return 'UEFI' if fw == 'efi' else 'Legacy'

    # ---------------------------------------------------------------- BIOS
    def bios(self) -> dict:
        f = self.fam
        a = dict(f.BIOS_DEFAUT)
        a.update(self.etat['bios'])
        cle, uefi, legacy = f.MODE_ATTR
        a[cle] = uefi if self.mode_demarrage() == 'UEFI' else legacy
        cle, oui, non = f.SECURE_ATTR
        try:
            a[cle] = oui if self.materiel()['secure_boot'] else non
        except ErreurBmc:
            pass
        return a

    def regler_bios(self, attributs: dict, agent: str = '', appliquer_si_eteint: bool = False):
        for k, v in attributs.items():
            r = self.fam.BIOS_REGISTRE.get(k)
            if r is None:
                raise ErreurBmc(f'The property {k} is not in the list of valid properties for the resource.',
                                'Base.1.12.PropertyUnknown', 400, [k])
            if r.get('lecture_seule'):
                raise ErreurBmc(f'The property {k} is a read only property and cannot be assigned a value.',
                                'Base.1.12.PropertyNotWritable', 400, [k])
            if 'valeurs' in r and v not in r['valeurs']:
                raise ErreurBmc(f'The value {v} for the property {k} is not in the list of acceptable values.',
                                'Base.1.12.PropertyValueNotInList', 400, [str(v), k])
        self.etat['bios_pending'].update(attributs)
        self.sauver()
        if appliquer_si_eteint and self.alimentation() == 'Off':
            self.appliquer_bios_en_attente()

    def appliquer_bios_en_attente(self) -> list[str]:
        """Attributs en attente appliqués (au démarrage, ou VM éteinte) ; effets réels : BootMode, SecureBoot."""
        p = self.etat['bios_pending']
        if not p:
            return []
        fait = []
        try:
            cle, uefi, _ = self.fam.MODE_ATTR
            if cle in p:
                self.hyp.mode_firmware(self.vm, 'efi' if p[cle] == uefi else 'bios')
                fait.append(cle)
        except ErreurHyperviseur as e:
            log.info('%s : BootMode reporté : %s', self.id, e)
            return []
        for k, v in p.items():
            if k != cle:
                self.etat['bios'][k] = v
                fait.append(k)
        self.etat['bios_pending'] = {}
        self._cache_hw = (0, None)
        self.sauver()
        self.lc('BIOS001', f'BIOS attributes applied: {", ".join(fait)}.', categorie='Configuration')
        return fait

    # ---------------------------------------------------------------- attributs iDRAC (racadm / Redfish OEM)
    def attributs(self) -> dict:
        return self.fam.attributs_bmc(self)

    def attr_set_interne(self, cle: str, valeur):
        self.etat['attributs'][cle] = valeur

    def attr_set(self, cle: str, valeur: str, agent: str = ''):
        self.fam.attribut_ecrire(self, cle, valeur, agent)

    # ---------------------------------------------------------------- média virtuel
    def media(self, emplacement: str) -> dict:
        return self.etat['vmedia'][emplacement]

    def inserer(self, emplacement: str, image: str, utilisateur: str = '', mdp: str = '', domaine: str = '',
                agent: str = '', attendre: bool = False):
        """Connecte une image distante : téléchargement en cache, dépôt sur le datastore, montage sur la VM.
        Réponse immédiate (comme une BMC) ; une mise sous tension attend la fin du montage."""
        if not self.licence_media():
            raise self.erreur('licence')
        m = self.media(emplacement)
        if m['inserted'] or m['etat'] in ('telechargement', 'depot', 'montage'):
            raise self.erreur('media_connecte')
        try:
            a = media.analyser(image)
        except media.ErreurMedia as e:
            raise ErreurBmc(str(e), self.fam.MSG['media_erreur'][0], 400) from None
        self.etat['vmedia'][emplacement] = dict(vide_media(), image=image, inserted=True, etat='telechargement',
                                                 protocole=a['protocole'], user=utilisateur or None,
                                                 connected_via='URI')
        self.sauver()
        self._media_pret.clear()
        self.lc('VRM0021', f'Remote file share {image} connection initiated.', categorie='Configuration', agent=agent)
        th = threading.Thread(target=self._monter, args=(emplacement, image, utilisateur, mdp, domaine, agent),
                              daemon=True, name=f'media-{self.id}')
        th.start()
        if attendre:
            th.join()
            if self.media(emplacement)['erreur']:
                raise ErreurBmc(self.media(emplacement)['erreur'], self.fam.MSG['media_erreur'][0], 400)

    def _monter(self, emplacement, image, utilisateur, mdp, domaine, agent):
        m = self.etat['vmedia'][emplacement]

        def prog(phase, lu, total):
            m['etat'] = phase
            m['progression'] = {'lu': lu, 'total': total}

        try:
            ligne = self.app.cache.recuperer(image, utilisateur, mdp, domaine, prog)
            hconf = self.app.hyp_config(self.cfg.vm.hypervisor)
            m['etat'] = 'depot'
            chemin_ds = self.app.cache.sur_datastore(ligne, self.hyp, self.vm, hconf.media_datastore,
                                                     hconf.media_folder, prog)
            m['etat'] = 'montage'
            if emplacement == '1':
                self.hyp.monter_iso(self.vm, chemin_ds)
            else:
                raise ErreurHyperviseur('second lecteur (RemovableDisk) absent de la VM')
            m.update(etat='connecte', sha256=ligne['sha256'], progression=None, cible=chemin_ds, erreur=None)
            self.lc('VRM0001', f'Virtual Media {image} connected.', categorie='Configuration', agent=agent)
        except (media.ErreurMedia, ErreurHyperviseur, OSError) as e:
            log.warning('%s : montage de %s impossible : %s', self.id, image, e)
            self.etat['vmedia'][emplacement] = dict(vide_media(), erreur=str(e))
            self.lc('RAC0720', f'Unable to connect the remote file share {image}: {traduire(str(e), "en")}', 'Warning',
                    categorie='Configuration', agent=agent)
        finally:
            self.sauver()
            if all(x['etat'] not in ('telechargement', 'depot', 'montage') for x in self.etat['vmedia'].values()):
                self._media_pret.set()

    def ejecter(self, emplacement: str, agent: str = ''):
        m = self.media(emplacement)
        if not m['inserted'] and m['etat'] == 'deconnecte':
            raise self.erreur('media_absent')
        if m['etat'] in ('telechargement', 'depot', 'montage'):
            raise self.erreur('media_en_cours')
        try:
            if emplacement == '1':
                self.hyp.demonter_iso(self.vm)
        except ErreurHyperviseur as e:
            raise ErreurBmc(str(e), 'Base.1.12.InternalError', 500) from None
        img = m['image']
        self.etat['vmedia'][emplacement] = vide_media()
        self.sauver()
        self.lc('VRM0002', f'Virtual Media {img} disconnected.', categorie='Configuration', agent=agent)

    def televerser(self, fichier: str, nom: str, agent: str = ''):
        """Image du poste de l'utilisateur (console virtuelle, « Map CD/DVD ») déjà reçue en fichier local."""
        if not self.licence_media():
            raise self.erreur('licence')
        ligne = self.app.cache.ajouter_fichier(fichier, nom)
        hconf = self.app.hyp_config(self.cfg.vm.hypervisor)
        self.etat['vmedia']['1'] = dict(vide_media(), image=nom, inserted=True, etat='depot', protocole='Local',
                                         connected_via='Applet')
        self._media_pret.clear()
        try:
            chemin_ds = self.app.cache.sur_datastore(ligne, self.hyp, self.vm, hconf.media_datastore,
                                                     hconf.media_folder)
            self.hyp.monter_iso(self.vm, chemin_ds)
            self.etat['vmedia']['1'].update(etat='connecte', sha256=ligne['sha256'], cible=chemin_ds)
            self.lc('VRM0001', f'Virtual Media {nom} mapped from the virtual console.', agent=agent)
        except (ErreurHyperviseur, media.ErreurMedia) as e:
            self.etat['vmedia']['1'] = dict(vide_media(), erreur=str(e))
            raise ErreurBmc(str(e), self.fam.MSG['media_erreur'][0], 400) from None
        finally:
            self._media_pret.set()
            self.sauver()

    # ---------------------------------------------------------------- tâches (Job Queue)
    def creer_job(self, nom: str, type_: str, message: str = 'Job scheduled.', etat: str = 'Scheduled',
                  cible: str | None = None, extra: dict | None = None) -> dict:
        with self._verrou:
            self.etat['compteur_jobs'] += 1
            n = int(time.time()) * 1000 % 10 ** 12 + self.etat['compteur_jobs'] % 1000
            jid = f'JID_{n:012d}'
            j = {'Id': jid, 'Name': nom, 'JobType': type_, 'JobState': etat, 'Message': message,
                 'MessageId': 'JCP001' if etat == 'Scheduled' else 'SYS053', 'PercentComplete': 0,
                 'StartTime': 'TIME_NOW', 'EndTime': 'TIME_NA', 'CompletionTime': None, 'TargetSettingsURI': cible,
                 'cree': time.time(), **(extra or {})}
            store.x('INSERT INTO jobs(bmc, jid, ts, json) VALUES(?,?,?,?)', (self.id, jid, time.time(), json.dumps(j)))
            self.sauver()
        self.lc('JCP027', f'The ({jid}) job was created.', categorie='Configuration')
        return j

    def maj_job(self, jid: str, **kw) -> dict:
        r = store.q('SELECT json FROM jobs WHERE bmc=? AND jid=?', (self.id, jid))
        if not r:
            raise self.erreur('job_absent', jid)
        j = json.loads(r[0]['json'])
        j.update(kw)
        if kw.get('JobState') in ('Completed', 'Failed', 'CompletedWithErrors'):
            j['CompletionTime'] = maintenant_iso()
            j['EndTime'] = maintenant_iso()
            j['PercentComplete'] = 100
        store.x('UPDATE jobs SET json=? WHERE bmc=? AND jid=?', (json.dumps(j), self.id, jid))
        return j

    def job(self, jid: str) -> dict:
        r = store.q('SELECT json FROM jobs WHERE bmc=? AND jid=?', (self.id, jid))
        if not r:
            raise self.erreur('job_absent', jid)
        return json.loads(r[0]['json'])

    def jobs(self) -> list[dict]:
        return [json.loads(r['json']) for r in store.q('SELECT json FROM jobs WHERE bmc=? ORDER BY ts', (self.id,))]

    def supprimer_job(self, jid: str, agent: str = ''):
        if jid == 'JID_CLEARALL' or jid == 'JID_CLEARALL_FORCE':
            store.x('DELETE FROM jobs WHERE bmc=?', (self.id,))
            self.etat['bios_pending'] = {}
            self.sauver()
        else:
            self.job(jid)
            store.x('DELETE FROM jobs WHERE bmc=? AND jid=?', (self.id, jid))
        self.lc('SUP018', f'Job {jid} deleted.', agent=agent)

    def avancer_jobs(self):
        """Tâches planifiées : un job de configuration BIOS se termine quand ses attributs ont été appliqués."""
        for j in self.jobs():
            if j['JobState'] in ('Scheduled', 'Running', 'New', 'Downloaded'):
                if j['JobType'] == 'BIOSConfiguration' and not self.etat['bios_pending']:
                    self.maj_job(j['Id'], JobState='Completed', Message='Job completed successfully.',
                                 MessageId='PR19')
                elif j['JobType'] == 'RealTimeNoRebootConfiguration' and time.time() - j['cree'] > 2:
                    self.maj_job(j['Id'], JobState='Completed', Message='Job completed successfully.',
                                 MessageId='SYS054')

    # ---------------------------------------------------------------- sessions (Redfish et interface web)
    def ouvrir_session(self, compte: cf.BmcAccount, origine: str) -> tuple[str, dict]:
        self.fermer_sessions_expirees()
        if len(self.sessions) >= 16:
            raise ErreurBmc('The maximum number of user sessions is reached.', 'Base.1.12.SessionLimitExceeded', 400)
        jeton = secrets.token_hex(16)
        sid = str(len(self.sessions) + 1 + int(time.time()) % 100000)
        s = {'id': sid, 'user': compte.username, 'role': compte.role, 'cree': time.time(), 'vu': time.time(),
             'origine': origine}
        self.sessions[jeton] = s
        self.lc('USR0030', f'Successfully logged in using {compte.username}, from {origine} and REDFISH.',
                categorie='Audit')
        return jeton, s

    def session(self, jeton: str) -> dict | None:
        s = self.sessions.get(jeton)
        if s and time.time() - s['vu'] < 1800:
            s['vu'] = time.time()
            return s
        self.sessions.pop(jeton, None)
        return None

    def fermer_sessions_expirees(self):
        for j, s in list(self.sessions.items()):
            if time.time() - s['vu'] > 1800:
                self.sessions.pop(j, None)

    # ---------------------------------------------------------------- surveillance (fil de l'appliance)
    def surveiller(self):
        """Toutes les 5 s : questions vSphere, changements d'alimentation faits hors BMC, démarrage unique consommé
        par un redémarrage de l'invité, tâches."""
        try:
            v = self.hyp.vm(self.vm)
            self.hyp.repondre_question(v)
            on = v.runtime.powerState == 'poweredOn'
            boot = v.runtime.bootTime.timestamp() if v.runtime.bootTime else None
        except Exception as e:  # noqa: BLE001 — hyperviseur injoignable : on réessaiera
            log.debug('%s : surveillance : %s', self.id, e)
            return
        etat = 'On' if on else 'Off'
        prec = self.etat.get('alimentation_vue')
        if prec and prec != etat:
            self.sel('SYS1001' if on else 'SYS1002', f'The system is powered {"on" if on else "off"}.')
        dern = self.etat.get('derniere_mise_sous_tension') or 0
        if on and boot and boot > dern + 5 and self.etat['boot']['enabled'] == 'Once':
            self._apres_demarrage('hors_bmc')
        if etat != prec:
            self.etat['alimentation_vue'] = etat
            self.sauver()
        if not on and self.etat['bios_pending']:
            self.appliquer_bios_en_attente()
        self.avancer_jobs()


# ============================================================================================ appliance
class Appliance:
    def __init__(self, dossier: str):
        self.dossier = dossier
        os.makedirs(dossier, exist_ok=True)
        store.ouvrir(os.path.join(dossier, 'kbmc.db'))
        self.coffre = crypto.Coffre(os.path.join(dossier, 'master.key'))
        self.cache = media.Cache(os.path.join(dossier, 'media'))
        self._verrou = threading.RLock()
        self._hyp: dict[str, Vsphere] = {}
        self.ecouteurs: list = []                 # rappels après chaque changement de configuration
        self.ip_admin = ''                        # adresse de l'interface d'administration (posée par le service)
        self.config, self.secrets = self._charger()
        self.bmcs: dict[str, ServeurSimule] = {}
        self._construire()

    # ---------------------------------------------------------------- persistance
    def _charger(self) -> tuple[cf.KbmcConfig, cf.Secrets]:
        d = store.kv_get('config')
        cfg = cf.validate(d) if d else cf.KbmcConfig()
        blob = store.kv_get('secrets')
        sec = cf.Secrets.model_validate(json.loads(self.coffre.dechiffrer(blob, 'secrets'))) if blob else cf.Secrets()
        return cfg, sec

    def enregistrer(self, cfg: cf.KbmcConfig, sec: cf.Secrets, acteur: str, action: str, detail: dict | None = None):
        cfg = cf.validate(cf.to_dict(cfg))          # règles de cohérence rejouées
        d = cf.to_dict(cfg)
        d.pop('secrets', None)
        with self._verrou:
            store.kv_set('config', d)
            store.kv_set('secrets', self.coffre.chiffrer(json.dumps(sec.model_dump(mode='json', exclude_none=True)),
                                                         'secrets'))
            ancien = self.config
            self.config, self.secrets = cf.validate(d), sec
            for hid in list(self._hyp):
                h = next((x for x in cfg.hypervisors if x.id == hid), None)
                o = next((x for x in ancien.hypervisors if x.id == hid), None)
                if h is None or h != o or sec.hypervisor_passwords.get(hid) != self._hyp[hid]._mdp:
                    self._hyp.pop(hid).fermer()
            self._construire()
        store.audit(acteur, action, '', detail or {})
        store.revision(acteur, action, d)
        for f in list(self.ecouteurs):
            try:
                f()
            except Exception:  # noqa: BLE001
                log.exception('rappel de configuration')

    def _construire(self):
        nouveaux = {}
        for b in self.config.bmcs:
            s = self.bmcs.get(b.id) if hasattr(self, 'bmcs') else None
            if s is not None:
                s.cfg = b
                nouveaux[b.id] = s
            else:
                nouveaux[b.id] = ServeurSimule(self, b)
        self.bmcs = nouveaux

    def copie(self) -> tuple[cf.KbmcConfig, cf.Secrets]:
        return self.config.model_copy(deep=True), self.secrets.model_copy(deep=True)

    # ---------------------------------------------------------------- hyperviseurs
    def hyp_config(self, hid: str) -> cf.Hypervisor:
        h = next((x for x in self.config.hypervisors if x.id == hid), None)
        if h is None:
            raise ErreurHyperviseur(f'hyperviseur {hid} non déclaré')
        return h

    def hyperviseur(self, hid: str) -> Vsphere:
        with self._verrou:
            if hid not in self._hyp:
                h = self.hyp_config(hid)
                mdp = self.secrets.hypervisor_passwords.get(hid)
                if not mdp:
                    raise ErreurHyperviseur(f'mot de passe de l\'hyperviseur {hid} absent')
                self._hyp[hid] = Vsphere(h.address, h.username, mdp, h.thumbprint,
                                         Perimetre(h.scope.name_prefix, list(h.scope.hosts),
                                                   list(h.scope.datacenters)), h.port)
            return self._hyp[hid]

    def bmc(self, bid: str) -> ServeurSimule:
        try:
            return self.bmcs[bid]
        except KeyError:
            raise ErreurBmc(f'BMC {bid} inconnue', 'Base.1.12.ResourceMissingAtURI', 404) from None

    # ---------------------------------------------------------------- certificats des BMC
    def certificat(self, bid: str) -> tuple[str, str]:
        """(certificat PEM, clé PEM) de la BMC ; auto-signé généré au besoin (CN = nom DNS, SAN = IP)."""
        b = next(x for x in self.config.bmcs if x.id == bid)
        cle = self.secrets.bmc_keys.get(bid)
        if b.certificate.pem and cle:
            return b.certificate.pem, cle
        cert, cle = crypto.certificat_autosigne(b.network.hostname, b.network.address.split('/')[0],
                                                [b.network.hostname])
        cfg, sec = self.copie()
        nb = next(x for x in cfg.bmcs if x.id == bid)
        nb.certificate = cf.BmcCertificate(mode='self-signed', pem=cert)
        sec.bmc_keys[bid] = cle
        self.enregistrer(cfg, sec, 'kbmc', 'bmc.certificat.genere', {'bmc': bid})
        return cert, cle

    # ---------------------------------------------------------------- fil de surveillance
    def demarrer_surveillance(self, arret: threading.Event):
        def boucle():
            while not arret.wait(5):
                for s in list(self.bmcs.values()):
                    s.surveiller()
                try:
                    store.purger(self.config.options.request_log_days)
                except Exception:  # noqa: BLE001
                    log.exception('purge')
        threading.Thread(target=boucle, daemon=True, name='surveillance').start()


def nouvelle_bmc_defaut(app: Appliance, solution: str = 'idrac9', **kw) -> dict:
    """Valeurs proposées par l'assistant pour une solution : premier modèle, firmware et licence par défaut, numéro
    de série aléatoire au format de l'éditeur, compte d'usine de l'éditeur."""
    p = personas.get(solution)
    d = {'solution': solution, 'model': next(iter(p.modeles)), 'firmware': p.fw_defaut, 'bios_version': p.bios_defaut,
         'license': p.licence_defaut, 'service_tag': p.serie(),
         'accounts': [{'slot': p.slots[0] if p.famille != 'dell' else 2, 'username': p.compte[0],
                       'role': 'Administrator'}]}
    d.update(copy.deepcopy(kw))
    return d
