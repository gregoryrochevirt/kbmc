"""Hyperviseur factice (même interface que kbmc.vsphere.Vsphere) et appliance de test."""
import http.server
import os
import shutil
import threading
import types

import pytest

from fastapi.testclient import TestClient

from kbmc import admin, configfile as cf, crypto, engine
from kbmc.vsphere import ErreurHyperviseur

engine.DELAI_DEMARRAGE_UNIQUE = 0.2        # remise de l'ordre persistant après le POST : raccourcie en test


class HypFactice:
    def __init__(self):
        self.on = False
        self.ordre = None
        self.setup = False
        self.firmware = 'efi'
        self.iso = None
        self.fichiers: dict[str, int] = {}
        self.gestes: list[str] = []
        self._mdp = 'secret-vc'

    def fermer(self):
        pass

    def vm(self, nom):
        return types.SimpleNamespace(_moId='vm-99',
                                     runtime=types.SimpleNamespace(powerState='poweredOn' if self.on else 'poweredOff',
                                                                   bootTime=None, question=None))

    def repondre_question(self, v):
        return None

    def materiel(self, nom):
        return {'uuid': '421276ee-d472-0a61-523e-875d5a25ed37', 'firmware': self.firmware, 'vcpu': 4,
                'coeurs_par_socket': 2, 'memoire_mo': 16384,
                'disques': [{'cle': 2000, 'unite': 0, 'controleur': 1000, 'octets': 40 << 30,
                             'uuid': '6000C29D1F2E3A4B5C6D7E8F90A1B2C3', 'nom': 'Hard disk 1'}],
                'cartes': [{'cle': 4000, 'mac': '00:50:56:92:aa:01', 'nom': 'Network adapter 1', 'connecte': True,
                            'reseau': 'lab'}],
                'alimentation': 'poweredOn' if self.on else 'poweredOff', 'outils': None, 'secure_boot': False,
                'hote': 'esx1'}

    def etat(self, nom):
        return 'poweredOn' if self.on else 'poweredOff'

    def allumer(self, nom):
        self.gestes.append(f'allumer ordre={self.ordre} iso={self.iso} setup={self.setup}')
        self.on = True

    def eteindre(self, nom):
        self.gestes.append('eteindre')
        self.on = False

    def reinitialiser(self, nom):
        self.gestes.append(f'reinit ordre={self.ordre}')

    def arret_propre(self, nom):
        raise ErreurHyperviseur('VMware Tools absents : arrêt propre impossible')

    def redemarrage_propre(self, nom):
        raise ErreurHyperviseur('VMware Tools absents : redémarrage propre impossible')

    def ordre_demarrage(self, nom, premier):
        self.ordre = premier

    def entrer_setup(self, nom, oui):
        self.setup = oui

    def mode_firmware(self, nom, mode):
        if self.on:
            raise ErreurHyperviseur('VM allumée')
        self.firmware = mode

    def fichier_existe(self, nom_vm, ds, chemin):
        return self.fichiers.get(f'[{ds}] {chemin}')

    def deposer(self, nom_vm, ds, chemin, source, progression=None):
        self.fichiers[f'[{ds}] {chemin}'] = os.path.getsize(source)

    def monter_iso(self, nom_vm, chemin_ds):
        self.iso = chemin_ds

    def demonter_iso(self, nom_vm):
        self.iso = None

    def iso_montee(self, nom_vm):
        return self.iso

    def capture_ecran(self, nom_vm):
        return b'\x89PNG\r\n\x1a\nfactice'

    def ticket_console(self, nom_vm):
        raise ErreurHyperviseur('pas de console sur l\'hyperviseur factice')


@pytest.fixture(scope='session')
def serveur_iso(tmp_path_factory):
    d = tmp_path_factory.mktemp('iso')
    (d / 'test.iso').write_bytes(os.urandom(256 * 1024))

    class H(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **k):
            super().__init__(*a, directory=str(d), **k)

        def log_message(self, *a):
            pass
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f'http://127.0.0.1:{srv.server_address[1]}'
    srv.shutdown()


@pytest.fixture
def app(tmp_path):
    texte = open(os.path.join(os.path.dirname(__file__), '..', 'docs', 'exemples', 'kbmc-config-exemple.yaml')).read()
    cfg = cf.load(texte)
    a = engine.Appliance(str(tmp_path / 'etat'))
    sec = cf.Secrets(hypervisor_passwords={'vc1': 'secret-vc'},
                     bmc_passwords={'srv-01': {'root': 'calvin', 'lecture': 'lecture1'}, 'srv-02': {'root': 'calvin'}})
    h = HypFactice()
    a._hyp['vc1'] = h
    a.enregistrer(cfg, sec, 'test', 'test.init')
    a._hyp['vc1'] = h
    a.factice = h
    yield a
    shutil.rmtree(tmp_path, ignore_errors=True)


@pytest.fixture
def sim(app):
    return app.bmc('srv-01')


@pytest.fixture
def client(sim):
    from fastapi.testclient import TestClient
    from kbmc import bmcapp
    return TestClient(bmcapp.creer(sim), base_url='https://testserver')


@pytest.fixture
def persona_client(app):
    """Fabrique : BMC simulée de la solution demandée (défauts de sa persona) liée à la VM factice srv-01,
    et son client HTTP."""
    from fastapi.testclient import TestClient
    from kbmc import bmcapp, engine as eng, personas

    def fab(solution: str):
        from kbmc import configfile as cfm
        cfg, sec = app.copie()
        P = personas.get(solution)
        d = eng.nouvelle_bmc_defaut(app, solution, id=f'p-{solution}', vm={'hypervisor': 'vc1', 'name': 'srv-01'},
                                    license=P.licences_media[-1],
                                    network={'address': '192.0.2.40/24', 'gateway': '192.0.2.254',
                                             'hostname': f'p-{solution}'})
        b = cfm.Bmc.model_validate(d)
        cfg.bmcs = [x for x in cfg.bmcs if x.id != b.id and x.vm.name != 'srv-01'] + [b]
        sec.bmc_passwords[b.id] = {P.compte[0]: P.compte[1]}
        app.enregistrer(cfg, sec, 'test', 'test.persona')
        s = app.bmc(b.id)
        return s, TestClient(bmcapp.creer(s), base_url='https://testserver')
    return fab


MDP = 'motdepasse-essai-12'


@pytest.fixture
def adm(app):
    """Client de l'API d'administration, session ouverte (compte admin, jeton CSRF)."""
    cfg, sec = app.copie()
    cfg.admin.password_hash = crypto.hash_password(MDP)
    app.enregistrer(cfg, sec, 'test', 'test.admin')
    etat = types.SimpleNamespace(ip_admin='127.0.0.1', erreurs=[], ecoutes={}, reseau_bmc=lambda: None)
    c = TestClient(admin.creer(app, etat), base_url='https://testserver')
    r = c.post('/api/connexion', json={'utilisateur': 'kbmc-admin', 'mot_de_passe': MDP})
    assert r.status_code == 200, r.text
    c.headers['X-Kbmc'] = r.json()['csrf']
    return c
