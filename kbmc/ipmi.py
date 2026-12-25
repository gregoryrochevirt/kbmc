"""IPMI sur le LAN (RMCP+, port 623/udp) d'une BMC simulée, à partir du serveur IPMI de pyghmi.

Pris en charge : mc info (Get Device ID : numéro IANA de l'éditeur simulé, 674 Dell, 47196 HPE, 19046 Lenovo), chassis status / power on|off|cycle|reset|
soft, chassis bootdev (pxe, disk, cdrom, bios ; options persistent et efiboot), mc guid, SOL (sol activate) relié au
port série réseau de la VM sur l'hôte ESXi. Les droits suivent le rôle du compte (ReadOnly : lecture seule).
Chaque commande est inscrite au journal des requêtes (protocole ipmi) ; les commandes non reconnues y sont marquées
« non implémentées ».
"""
from __future__ import annotations

import collections
import hashlib
import hmac
import logging
import os
import queue
import socket
import struct
import threading
import time
import uuid

from pyghmi.ipmi import bmc as pbmc
from pyghmi.ipmi.private import constants as pconst, serversession as pserv, session as psession

from . import store
from .engine import ErreurBmc

log = logging.getLogger('kbmc.ipmi')

# bootdev IPMI (paramètre 5, octet 2 bits 5:2) ↔ BootSourceOverrideTarget
IPMI_VERS_CIBLE = {0: 'None', 1: 'Pxe', 2: 'Hdd', 5: 'Cd', 6: 'BiosSetup', 0xf: 'Floppy'}
CIBLE_VERS_IPMI = {'None': 0, 'Pxe': 1, 'Hdd': 2, 'Cd': 5, 'BiosSetup': 6, 'Floppy': 0xf}
NOMS = {(6, 1): 'mc info', (6, 2): 'mc reset cold', (6, 0x37): 'mc guid', (6, 0x48): 'sol activate',
        (6, 0x49): 'sol deactivate', (0, 1): 'chassis status', (0, 2): 'chassis power', (0, 8): 'chassis bootdev',
        (0, 9): 'chassis bootparam get'}
LECTURE = {(6, 1), (6, 0x37), (0, 1), (0, 9)}


class SessionRmcp(pserv.ServerSession):
    """Session RMCP+ côté BMC avec les suites de chiffrement 3 (HMAC-SHA1, HMAC-SHA1-96, AES-CBC-128) et 17
    (HMAC-SHA256, HMAC-SHA256-128, AES-CBC-128) — 17 est la suite par défaut d'ipmitool 1.8.19 et des iDRAC 9.
    La suite est choisie d'après la demande du client (RMCP+ Open Session Request, IPMI 2.0 § 13.17)."""

    def create_open_session_response(self, request):
        auth = request[12] if len(request) > 12 else 1
        sha256 = auth == 3
        self.currhashlib = hashlib.sha256 if sha256 else hashlib.sha1
        self.currhashlen = 16 if sha256 else 12
        self._integ = 'sha256' if sha256 else 'sha1'
        clienttag = request[0]
        self.clientsessionid = request[4:8]
        self.managedsessionid = os.urandom(4)
        self.privlevel = 4
        return (bytearray([clienttag, 0, self.privlevel, 0]) + self.clientsessionid + self.managedsessionid
                + bytearray([0, 0, 0, 8, 3 if sha256 else 1, 0, 0, 0,
                             1, 0, 0, 8, 4 if sha256 else 1, 0, 0, 0,
                             2, 0, 0, 8, 1, 0, 0, 0]))

    def _got_rakp1(self, data):
        clienttag = data[0]
        self.Rm = data[8:24]
        self.rolem = data[24]
        self.maxpriv = self.rolem & 0b111
        self.username = bytes(data[28:28 + data[27]])
        nom = self.username.decode('utf-8', 'replace')
        if not data[27] or nom not in self.authdata:
            # RAKP 2 avec le statut 0x0D (nom non autorisé) : le client échoue tout de suite
            self.send_payload(bytearray([clienttag, 0x0d, 0, 0]) + self.clientsessionid,
                              pconst.payload_types['rakp2'], retry=False)
            return
        self.uuiddata = self.uuid.bytes
        self.Rc = os.urandom(16)
        hmacdata = (self.clientsessionid + self.managedsessionid + self.Rm + self.Rc + self.uuiddata
                    + bytearray([self.rolem, len(self.username)])) + self.username
        self.kuid = self.authdata[nom].encode('utf-8')
        if self.kg is None:
            self.kg = self.kuid
        authcode = hmac.new(self.kuid, bytes(hmacdata), self.currhashlib).digest()
        self.send_payload(bytearray([clienttag, 0, 0, 0]) + self.clientsessionid + self.Rc + self.uuiddata + authcode,
                          pconst.payload_types['rakp2'], retry=False)

    def _got_rakp3(self, data):
        h = self.currhashlib
        self.sik = hmac.new(self.kg, bytes(self.Rm + self.Rc) + struct.pack('2B', self.rolem, len(self.username))
                            + self.username, h).digest()
        self.k1 = hmac.new(self.sik, b'\x01' * 20, h).digest()
        self.k2 = hmac.new(self.sik, b'\x02' * 20, h).digest()
        self.aeskey = self.k2[0:16]
        attendu = hmac.new(self.kuid, bytes(self.Rc + self.clientsessionid
                                            + struct.pack('2B', self.rolem, len(self.username)) + self.username),
                           h).digest()
        recu = bytes(data[8:])
        clienttag = data[0]
        if data[1] != 0:
            return
        if not hmac.compare_digest(attendu, recu):
            # RAKP 4 statut 0x0F (code d'intégrité invalide) : mot de passe faux
            self.send_payload(bytearray([clienttag, 0x0f, 0, 0]) + self.clientsessionid,
                              pconst.payload_types['rakp4'], retry=False)
            return
        self.localsid = struct.unpack('<I', self.managedsessionid)[0]
        self.ipmicallback = self.handle_client_request
        self._send_rakp4(clienttag, 0)

    def _send_rakp4(self, tagvalue, statuscode):
        payload = bytearray([tagvalue, statuscode, 0, 0]) + self.clientsessionid
        hmacdata = bytes(self.Rm + self.managedsessionid + self.uuiddata)
        payload += hmac.new(self.sik, hmacdata, self.currhashlib).digest()[:self.currhashlen]
        self.send_payload(payload, pconst.payload_types['rakp4'], retry=False)
        self.confalgo = 'aes'
        self.integrityalgo = self._integ
        self.sequencenumber = 1
        self.sessionid = struct.unpack('<I', struct.pack('4B', *self.clientsessionid))[0]


pserv.ServerSession = SessionRmcp       # IpmiServer instancie la classe par son nom de module


class BmcIpmi(pbmc.Bmc):
    def __init__(self, sim, adresse: str, port: int = 623):
        self.sim = sim
        comptes = {a.username: sim.mot_de_passe(a.username) for a in sim.comptes()
                   if a.enabled and a.ipmi and sim.mot_de_passe(a.username)}
        cle = (adresse, port)
        if cle in _SOCKETS:
            # pyghmi ne sait pas fermer un socket de serveur (sa boucle d'E/S garde la liste des sockets et se sert
            # du premier pour se réveiller) : à l'arrêt d'une BMC, le socket reste ouvert et muet ; il est repris
            # ici quand la BMC redémarre sur la même adresse.
            orig = psession.Session.__dict__['_assignsocket']
            psession.Session._assignsocket = classmethod(lambda cls, *a, **k: _SOCKETS[cle])
            try:
                super().__init__(comptes, port=port, bmcuuid=uuid.UUID(sim.uuid_service), address=adresse)
            finally:
                psession.Session._assignsocket = orig
        else:
            super().__init__(comptes, port=port, bmcuuid=uuid.UUID(sim.uuid_service), address=adresse)
            _SOCKETS[cle] = self.serversocket
        fw = sim.cfg.firmware.split('.')
        self.deviceid, self.revision = 0x20, 0x81
        self.firmwaremajor, self.firmwareminor = int(fw[0]), int(fw[1])
        self.additionaldevices = 0xbf
        self.mfgid, self.prodid = sim.persona.iana, sim.persona.produit_ipmi
        self.serie: socket.socket | None = None
        self._fil_serie: threading.Thread | None = None
        # Les actions sur la VM (alimentation, ordre de démarrage) prennent plusieurs secondes côté hyperviseur :
        # la réponse IPMI part tout de suite et l'action est exécutée dans l'ordre par un fil dédié. Sinon ipmitool
        # (délai de 1 s) retransmet la requête et l'action est exécutée plusieurs fois.
        self._file: queue.Queue = queue.Queue()
        threading.Thread(target=self._executer, daemon=True, name=f'ipmi-{sim.id}').start()

    def _executer(self):
        while True:
            f = self._file.get()
            try:
                if f is None:
                    return
                f()
            except Exception:  # noqa: BLE001
                log.exception('%s : action ipmi', self.sim.id)
            finally:
                self._file.task_done()

    def _differer(self, f) -> int:
        self._file.put(f)
        return 0

    def _attendre(self, delai: float = 0.8):
        fin = time.time() + delai
        while self._file.unfinished_tasks and time.time() < fin:
            time.sleep(0.05)

    # ---------------------------------------------------------------- journal et droits
    def handle_raw_request(self, request, session):
        cle = (request['netfn'], request['command'])
        role = self._role(session)
        t0 = time.time()
        implemente = cle in NOMS
        try:
            if cle not in LECTURE and implemente and role not in ('Administrator', 'Operator'):
                session.send_ipmi_response(code=0xd4)      # privilège insuffisant
            else:
                super().handle_raw_request(request, session)
        finally:
            try:
                store.x('INSERT INTO requetes(ts, bmc, proto, client, methode, chemin, statut, ms, implemente, outil) '
                        'VALUES(?,?,?,?,?,?,?,?,?,?)',
                        (t0, self.sim.id, 'ipmi', str(getattr(session, 'sockaddr', ('?',))[0]), 'ipmi',
                         NOMS.get(cle, f'netfn=0x{cle[0]:02x} cmd=0x{cle[1]:02x}'), 0,
                         int((time.time() - t0) * 1000), 1 if implemente else 0, 'ipmitool'))
            except Exception:  # noqa: BLE001
                log.exception('journal ipmi')

    def _role(self, session) -> str:
        u = getattr(session, 'username', b'')
        u = u.decode('utf-8', 'replace') if isinstance(u, (bytes, bytearray)) else str(u)
        a = next((x for x in self.sim.comptes() if x.username == u), None)
        return a.role if a else 'None'

    def send_device_id(self, session):
        """Get Device ID (IPMI 2.0 § 20.1) : identifiant de fabricant sur 3 octets, produit sur 2."""
        fw_min = int(str(self.firmwareminor), 16) if self.firmwareminor < 100 else 0
        d = [self.deviceid, self.revision, self.firmwaremajor & 0x7f, fw_min, 0x02, self.additionaldevices]
        d += list(struct.pack('<I', self.mfgid)[:3]) + list(struct.pack('<H', self.prodid))
        d += [0, 0, 0, 0]          # révision auxiliaire du micrologiciel
        session.send_ipmi_response(data=d)

    def get_system_guid(self):
        return uuid.UUID(self.sim.materiel()['uuid'])

    def cold_reset(self):
        self.sim.lc('RAC0182', f'The {self.sim.persona.nom} firmware was rebooted (simulated: the service stays '
                    'available).', agent='ipmi')
        return 0

    # ---------------------------------------------------------------- alimentation
    def get_power_state(self):
        self._attendre()
        return 'on' if self.sim.alimentation() == 'On' else 'off'

    def get_chassis_status(self, session):
        """Get Chassis Status : état d'alimentation et politique de reprise secteur (attribut BIOS AcPwrRcvry)."""
        self._attendre()
        try:
            on = self.sim.alimentation() == 'On'
        except ErreurBmc:
            return session.send_ipmi_response(code=0xd5)
        politique = {'Off': 0, 'Last': 1, 'On': 2}.get(self.sim.bios().get('AcPwrRcvry'), 1)
        session.send_ipmi_response(data=[(1 if on else 0) | (politique << 5), 0, 0, 0])

    def is_active(self):
        return self.sim.alimentation() == 'On'

    def _reset(self, t: str):
        try:
            self.sim.reset(t, 'ipmi')
            return 0
        except ErreurBmc as e:
            log.info('%s ipmi %s : %s', self.sim.id, t, e.message)
            return 0 if e.statut == 409 else 0xd5

    def power_on(self):
        return self._differer(lambda: self._reset('On'))

    def power_off(self):
        return self._differer(lambda: self._reset('ForceOff'))

    def power_cycle(self):
        return self._differer(lambda: self._reset('PowerCycle'))

    def power_reset(self):
        return self._differer(lambda: self._reset('ForceRestart'))

    def power_shutdown(self):
        return self._differer(lambda: self._reset('GracefulShutdown'))

    def pulse_diag(self):
        return self._differer(lambda: self._reset('Nmi'))

    # ---------------------------------------------------------------- démarrage
    def get_system_boot_options(self, request, session):
        self._attendre()
        if request['data'][0] != 5:
            return session.send_ipmi_response(code=0x80)
        b = self.sim.etat['boot']
        valide = b['enabled'] != 'Disabled'
        o1 = (0x80 if valide else 0) | (0x40 if b['enabled'] == 'Continuous' else 0) | \
             (0x20 if self.sim.mode_demarrage() == 'UEFI' else 0)
        dev = CIBLE_VERS_IPMI.get(b['target'], 0) if valide else 0
        session.send_ipmi_response(data=[1, 5, o1, dev << 2, 0, 0, 0])

    def set_system_boot_options(self, request, session):
        d = request['data']
        if d[0] in (0, 3, 4):
            return session.send_ipmi_response()
        if d[0] != 5 or len(d) < 3:
            return session.send_ipmi_response(code=0x80)
        cible = IPMI_VERS_CIBLE.get((d[2] >> 2) & 0xf)
        if cible is None:
            return session.send_ipmi_response(code=0xcc)
        valide, persistant, efi = bool(d[1] & 0x80), bool(d[1] & 0x40), bool(d[1] & 0x20)
        if valide and cible in ('Floppy', 'Utilities', 'SDCard', 'UefiHttp', 'UefiTarget'):
            return session.send_ipmi_response(code=0xcc)

        def regler():
            try:
                self.sim.regler_demarrage(cible if valide else 'None',
                                          ('Continuous' if persistant else 'Once') if valide and cible != 'None'
                                          else 'Disabled', None, 'ipmi')
            except ErreurBmc as e:
                log.info('%s ipmi bootdev : %s', self.sim.id, e.message)
        self._differer(regler)
        if efi is False and valide and self.sim.mode_demarrage() == 'UEFI':
            log.debug('bootdev sans efiboot sur une VM UEFI : mode conservé')
        session.send_ipmi_response()

    # ---------------------------------------------------------------- SOL
    def activate_payload(self, request, session):
        if self.sim.cfg.sol_port is None:
            return session.send_ipmi_response(code=0x81)
        if self.iohandler is None:
            self.iohandler = self._clavier
        super().activate_payload(request, session)
        if self.sol is not None:
            self._ouvrir_serie()

    def deactivate_payload(self, request, session):
        super().deactivate_payload(request, session)
        self._fermer_serie()

    def _clavier(self, data):
        s = self.serie
        if s is not None:
            try:
                s.sendall(data if isinstance(data, (bytes, bytearray)) else str(data).encode())
            except OSError:
                self._fermer_serie()

    def _ouvrir_serie(self):
        self._fermer_serie()
        try:
            hote = self.sim.hyp.hote_serie(self.sim.vm)
            if hote is None:
                raise OSError('port série réseau absent de la VM')
            self.serie = socket.create_connection(hote, timeout=10)
            self.serie.settimeout(None)
        except (OSError, Exception) as e:  # noqa: BLE001 — erreur d'hyperviseur comprise
            log.warning('%s : SOL indisponible : %s', self.sim.id, e)
            if self.sol is not None:
                self.sol.send_data(f'\r\n[kbmc] SOL indisponible : {e}\r\n')
            self.serie = None
            return
        self.sim.lc('SOL0001', 'Serial over LAN session started.', agent='ipmi')

        def lire(sock):
            while True:
                try:
                    b = sock.recv(4096)
                except OSError:
                    break
                if not b:
                    break
                sol = self.sol
                if sol is not None:
                    sol.send_data(b)
        self._fil_serie = threading.Thread(target=lire, args=(self.serie,), daemon=True,
                                           name=f'sol-{self.sim.id}')
        self._fil_serie.start()

    def _fermer_serie(self):
        s, self.serie = self.serie, None
        if s is not None:
            try:
                s.close()
            except OSError:
                pass

    def fermer(self):
        """Arrêt : les paquets reçus sur l'adresse sont ignorés (voir __init__ pour la reprise du socket)."""
        self._fermer_serie()
        self._file.put(None)
        psession.Session.bmc_handlers[self.serversocket] = {0: _Muet()}


class _Muet:
    """Gestionnaire pyghmi d'une adresse dont la BMC est arrêtée : tout paquet est ignoré."""
    def __init__(self):
        self.pktqueue = collections.deque()

    def process_pktqueue(self):
        self.pktqueue.clear()


_SOCKETS: dict[tuple[str, int], socket.socket] = {}


_boucle: threading.Thread | None = None


def demarrer_boucle():
    """Boucle d'E/S commune de pyghmi (un fil pour toutes les BMC)."""
    global _boucle
    if _boucle is not None:
        return

    def tourner():
        while True:
            if not psession.iosockets:
                time.sleep(1)
                continue
            try:
                psession.Session.wait_for_rsp(timeout=1)
            except Exception:  # noqa: BLE001
                log.exception('boucle ipmi')
                time.sleep(1)
    _boucle = threading.Thread(target=tourner, daemon=True, name='ipmi')
    _boucle.start()
