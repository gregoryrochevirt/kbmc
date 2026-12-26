"""Accès administrateur (règle commune des appliances) : propriétés OVF, premier démarrage, enrôlement par code,
double authentification facultative, limite des échecs, bannière de la console, kbmc-ctl reset-admin."""
import importlib.util
import os
import re
import types
import xml.etree.ElementTree as ET

import pytest
from fastapi.testclient import TestClient

from kbmc import acces, admin, crypto, ctl, firstboot, store

RACINE = os.path.join(os.path.dirname(__file__), '..')
MDP = 'motdepasse-essai-12'
NS = {'o': 'http://schemas.dmtf.org/ovf/envelope/1'}
O = '{http://schemas.dmtf.org/ovf/envelope/1}'


def client(app):
    etat = types.SimpleNamespace(ip_admin='127.0.0.1', erreurs=[], ecoutes={}, reseau_bmc=lambda: None)
    return TestClient(admin.creer(app, etat), base_url='https://testserver')


def sans_compte(app):
    cfg, sec = app.copie()
    cfg.admin.password_hash = None
    sec.admin_totp = None
    app.enregistrer(cfg, sec, 'test', 'test.sans_compte')


def avec_mdp(app, totp_au_deploiement=False):
    cfg, sec = app.copie()
    cfg.admin.username = 'kbmc-admin'
    cfg.admin.password_hash = crypto.hash_password(MDP)
    sec.admin_totp = None
    app.enregistrer(cfg, sec, 'test', 'test.mdp')
    store.kv_set('totp-enrolement', 'kbmc-admin' if totp_au_deploiement else None)


# ------------------------------------------------------------------------------------------------ OVF
def test_proprietes_ovf_communes(tmp_path):
    spec = importlib.util.spec_from_file_location('ovf', os.path.join(RACINE, 'appliance', 'ovf.py'))
    ovf = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ovf)
    disque = tmp_path / 'd.vmdk'
    disque.write_bytes(b'x')
    x = ET.fromstring(ovf.ovf('9.9.9', str(disque), 1, 1024))
    assert x.get('{http://www.w3.org/XML/1998/namespace}lang') == 'fr-FR'
    ps = x.find('.//o:ProductSection', NS)
    ordre = [p.get(f'{O}key') for p in ps.findall('o:Property', NS)]
    assert ordre == ['kbmc.hostname', 'kbmc.ntp', 'kbmc.ip', 'kbmc.gateway', 'kbmc.dns', 'kbmc.domain',
                     'kbmc.admin_user', 'kbmc.admin_password', 'kbmc.admin_totp',
                     'kbmc.config', 'kbmc.config_url', 'kbmc.passphrase']
    cats = [c.text for c in ps.findall('o:Category', NS)]
    assert cats == ['Système', 'Réseau', 'Compte administrateur', 'Fichier de configuration']
    p = {e.get(f'{O}key'): e for e in ps.findall('o:Property', NS)}
    assert p['kbmc.admin_user'].get(f'{O}value') == 'kbmc-admin'
    assert p['kbmc.admin_user'].get(f'{O}qualifiers') == 'MinLen(3),MaxLen(32)'
    assert p['kbmc.admin_totp'].get(f'{O}type') == 'boolean' and p['kbmc.admin_totp'].get(f'{O}value') == 'false'
    mdp = p['kbmc.admin_password']
    assert mdp.get(f'{O}type') == 'string' and mdp.get(f'{O}password') == 'true' and mdp.get(f'{O}value') == ''
    assert 'MinLen' not in (mdp.get(f'{O}qualifiers') or '')          # vide admis : code d'enrôlement
    # seules valeurs préremplies : les défauts de la règle commune
    assert {k for k, e in p.items() if e.get(f'{O}value')} == {'kbmc.admin_user', 'kbmc.admin_totp'}
    # traduction anglaise : un Msg par libellé, description et catégorie
    en = {m.get(f'{O}msgid'): m.text for m in x.findall('o:Strings/o:Msg', NS)}
    assert x.find('o:Strings', NS).get('{http://www.w3.org/XML/1998/namespace}lang') == 'en-US'
    assert en['kbmc.admin_totp.label'] == 'Enable two-factor authentication (TOTP)'
    for e in ps.iter():
        if e.get(f'{O}msgid'):
            assert e.get(f'{O}msgid') in en
    assert sorted(v for k, v in en.items() if k.startswith('cat.')) == \
        sorted(['System', 'Network', 'Administrator account', 'Configuration file'])


# ------------------------------------------------------------------------------------------------ premier démarrage
@pytest.fixture
def premier(tmp_path, monkeypatch):
    """firstboot exécuté hors appliance : propriétés OVF données, système et console simulés."""
    d = tmp_path / 'etat'
    monkeypatch.setattr(firstboot, 'DATA', str(d))
    monkeypatch.setattr(firstboot, 'appliquer_systeme', lambda c: None)
    bannieres, consoles = [], []
    monkeypatch.setattr(acces, 'ecrire_banniere', bannieres.append)
    monkeypatch.setattr(acces, 'appliquer_mdp_console', lambda m: consoles.append(m) or 'console : même mot de passe')

    def lancer(props):
        monkeypatch.setattr(firstboot, 'proprietes_ovf', lambda: props)
        assert firstboot._principal([]) == 0
        from kbmc.engine import Appliance
        return Appliance(str(d)), bannieres[-1], consoles
    return lancer


def test_premier_demarrage_mdp_sans_totp(premier):
    app, ban, consoles = premier({'kbmc.hostname': 'kbmc-essai', 'kbmc.ip': '192.0.2.20/24', 'kbmc.gateway': '192.0.2.1',
                                  'kbmc.dns': '192.0.2.53', 'kbmc.domain': 'exemple.test', 'kbmc.ntp': 'ntp.exemple.test',
                                  'kbmc.admin_user': 'kbmc-admin', 'kbmc.admin_password': MDP, 'kbmc.admin_totp': 'false'})
    c = app.config
    assert c.admin.username == 'kbmc-admin' and crypto.check_password(MDP, c.admin.password_hash)
    assert c.network.admin.search == ['exemple.test'] and c.system.ntp == ['ntp.exemple.test']
    assert store.kv_get('totp-enrolement') is None and store.kv_get('mdp-ovf') is True
    assert store.kv_get(acces.ASSISTANT) is True            # compte créé au déploiement : assistant à la 1re connexion
    assert consoles == [MDP]
    assert 'https://192.0.2.20/' in ban and 'kbmc-admin' in ban and 'enrolment code' not in ban
    assert 'sudo kbmc-ctl reset-admin' in ban and 'kbmc-ops' in ban
    assert 'Domains=exemple.test' in firstboot.fichier_reseau(c)


def test_premier_demarrage_totp_coche(premier):
    app, ban, _ = premier({'kbmc.admin_user': 'ops-bmc', 'kbmc.admin_password': MDP, 'kbmc.admin_totp': 'True'})
    assert app.config.admin.username == 'ops-bmc' and store.kv_get('totp-enrolement') == 'ops-bmc'
    assert 'QR code' in ban


def test_premier_demarrage_sans_mdp(premier):
    app, ban, consoles = premier({'kbmc.admin_user': '', 'kbmc.admin_password': ''})
    assert app.config.admin.username == 'kbmc-admin' and app.config.admin.password_hash is None
    code = open(os.path.join(app.dossier, acces.FICHIER_CODE)).read().strip()
    assert re.fullmatch(r'[0-9A-F]{4}(-[0-9A-F]{4}){3}', code) and code in ban and consoles == []


def test_premier_demarrage_mdp_refuse(premier):
    app, ban, consoles = premier({'kbmc.admin_user': 'Admin.X', 'kbmc.admin_password': 'court'})
    assert app.config.admin.username == 'kbmc-admin' and app.config.admin.password_hash is None
    assert "Mot de passe de l'OVF refusé" in ban and 'OVF password rejected' in ban
    assert 'kbmc.admin_user refusé' in ban and consoles == []


# ------------------------------------------------------------------------------------------------ enrôlement web
def test_enrolement_sans_totp(app):
    sans_compte(app)
    c = client(app)
    assert c.get('/api/public').json()['installation'] is True
    r = c.post('/api/installation/debut', json={'code': '0000-0000-0000-0000'}, headers={'X-Kbmc-Langue': 'en'})
    assert r.status_code == 403 and r.json()['erreur'] == 'Incorrect enrolment code (shown on the VM console).'
    code = acces.code_enrolement(app.dossier)
    d = c.post('/api/installation/debut', json={'code': code.lower()}).json()
    assert d['utilisateur'] == 'kbmc-admin' and d['qr_svg'].startswith('<svg') and len(d['secret']) == 32
    assert d['uri'].startswith('otpauth://totp/kbmc%20%28') and 'issuer=kbmc&algorithm=SHA1&digits=6&period=30' in d['uri']
    r = c.post('/api/installation', json={'jeton': d['jeton'], 'utilisateur': 'Bad.Name', 'mot_de_passe': MDP},
               headers={'X-Kbmc-Langue': 'en'})
    assert r.status_code == 400 and r.json()['erreur'].startswith('User name: 3 to 32 characters')
    r = c.post('/api/installation', json={'jeton': d['jeton'], 'utilisateur': 'ops-admin', 'mot_de_passe': MDP,
                                          'confirmation': MDP, 'totp_active': False})
    assert r.status_code == 200, r.text
    assert not os.path.exists(os.path.join(app.dossier, acces.FICHIER_CODE))
    assert c.post('/api/installation/debut', json={'code': code}).status_code == 409
    r = c.post('/api/connexion', json={'utilisateur': 'ops-admin', 'mot_de_passe': MDP})
    assert r.status_code == 200 and r.json()['totp'] is False


def test_enrolement_avec_totp(app):
    sans_compte(app)
    c = client(app)
    d = c.post('/api/installation/debut', json={'code': acces.code_enrolement(app.dossier)}).json()
    r = c.post('/api/installation', json={'jeton': d['jeton'], 'utilisateur': 'kbmc-admin', 'mot_de_passe': MDP,
                                          'totp_active': True, 'code_totp': '000000'})
    assert r.status_code == 400
    r = c.post('/api/installation', json={'jeton': d['jeton'], 'utilisateur': 'kbmc-admin', 'mot_de_passe': MDP,
                                          'totp_active': True, 'code_totp': crypto.totp_code(d['secret'])})
    assert r.status_code == 200 and app.secrets.admin_totp == d['secret']
    r = c.post('/api/connexion', json={'utilisateur': 'kbmc-admin', 'mot_de_passe': MDP}, headers={'X-Kbmc-Langue': 'en'})
    assert r.status_code == 401 and r.json()['totp_requis'] is True
    assert r.json()['erreur'] == 'Enter the 6-digit code from the authenticator app.'


def test_connexion_mdp_seul(app):
    avec_mdp(app)
    c = client(app)
    r = c.post('/api/connexion', json={'utilisateur': 'kbmc-admin', 'mot_de_passe': MDP})
    assert r.status_code == 200 and r.json()['totp'] is False


def test_totp_demande_au_deploiement(app):
    avec_mdp(app, totp_au_deploiement=True)
    c = client(app)
    r = c.post('/api/connexion', json={'utilisateur': 'kbmc-admin', 'mot_de_passe': MDP})
    d = r.json()
    assert r.status_code == 401 and d['totp_enrolement'] is True and d['qr_svg'].startswith('<svg')
    assert 'kbmc_admin' not in r.cookies                          # aucune session avant l'enregistrement
    r = c.post('/api/connexion/totp', json={'jeton': d['jeton'], 'code': '123456'}, headers={'X-Kbmc-Langue': 'en'})
    assert r.status_code == 400 and r.json()['erreur'] == "Incorrect code: check the phone's clock, then try again."
    r = c.post('/api/connexion/totp', json={'jeton': d['jeton'], 'code': crypto.totp_code(d['secret'])})
    assert r.status_code == 200 and r.json()['totp'] is True and app.secrets.admin_totp == d['secret']
    assert store.kv_get('totp-enrolement') is None
    c2 = client(app)
    assert c2.post('/api/connexion', json={'utilisateur': 'kbmc-admin', 'mot_de_passe': MDP}).json().get('totp_requis')


def test_totp_desactivable_par_code(app):
    avec_mdp(app)
    c = client(app)
    c.headers['X-Kbmc'] = c.post('/api/connexion', json={'utilisateur': 'kbmc-admin', 'mot_de_passe': MDP}).json()['csrf']
    d = c.post('/api/moi/totp/debut').json()
    assert c.post('/api/moi/totp/confirmer', json={'code': crypto.totp_code(d['secret'])}).status_code == 200
    assert c.get('/api/moi').json()['totp'] is True
    assert c.post('/api/moi/totp/retirer', json={'code': '000000'}).status_code == 400
    assert c.post('/api/moi/totp/retirer', json={'code': crypto.totp_code(d['secret'])}).status_code == 200
    assert app.secrets.admin_totp is None


def test_trop_d_echecs(app):
    avec_mdp(app)
    c = client(app)
    for _ in range(5):
        r = c.post('/api/connexion', json={'utilisateur': 'kbmc-admin', 'mot_de_passe': 'faux-faux-faux'},
                   headers={'X-Kbmc-Langue': 'en'})
        assert r.status_code == 401 and r.json()['erreur'] == 'Invalid user name, password or code.'
    r = c.post('/api/connexion', json={'utilisateur': 'kbmc-admin', 'mot_de_passe': MDP}, headers={'X-Kbmc-Langue': 'fr'})
    assert r.status_code == 429 and r.json()['erreur'] == "Trop d'échecs : réessayer dans 5 minutes."


def test_mdp_ovf_propose_puis_change(app, monkeypatch, tmp_path):
    avec_mdp(app)
    store.kv_set('mdp-ovf', True)
    monkeypatch.setenv('KBMC_CONSOLE_SYNC', '1')
    c = client(app)
    c.headers['X-Kbmc'] = c.post('/api/connexion', json={'utilisateur': 'kbmc-admin', 'mot_de_passe': MDP}).json()['csrf']
    assert c.get('/api/moi').json()['mdp_ovf'] is True
    r = c.post('/api/moi/mot-de-passe', json={'actuel': 'faux-faux-faux', 'nouveau': 'nouveau-mdp-1234'},
               headers={'X-Kbmc-Langue': 'en'})
    assert r.status_code == 403 and r.json()['erreur'] == 'Current password is incorrect.'
    assert c.post('/api/moi/mot-de-passe', json={'actuel': MDP, 'nouveau': 'nouveau-mdp-1234'}).status_code == 200
    assert c.get('/api/moi').json()['mdp_ovf'] is False
    f = os.path.join(app.dossier, acces.DEMANDE_CONSOLE)        # compte console : même mot de passe (root l'applique)
    assert open(f).read() == 'nouveau-mdp-1234' and oct(os.stat(f).st_mode & 0o777) == '0o600'


# ------------------------------------------------------------------------------------------------ console
def test_banniere():
    t = acces.texte_banniere('9.9.9', None, 'AA:BB', 'kbmc-admin', 'ABCD-0123-4567-89EF')
    assert 'kbmc 9.9.9' in t and 'https://\\4/' in t and 'AA:BB' in t
    assert "Code d'enrôlement / enrolment code : ABCD-0123-4567-89EF" in t
    assert 'Mot de passe oublié / forgotten password : connexion console kbmc-ops, puis « sudo kbmc-ctl reset-admin »' in t


def test_reset_admin(app, monkeypatch):
    avec_mdp(app)
    cfg, sec = app.copie()
    sec.admin_totp = crypto.totp_secret()
    app.enregistrer(cfg, sec, 'test', 'test.totp')
    c = client(app)
    store.kv_set('totp-enrolement', None)
    monkeypatch.setattr(ctl, 'DATA', app.dossier)
    monkeypatch.setattr(firstboot, 'DATA', app.dossier)
    gestes = []
    monkeypatch.setattr(ctl, '_systemctl', lambda *a: gestes.append(a) or types.SimpleNamespace(returncode=0))
    monkeypatch.setattr(ctl, '_banniere', lambda: gestes.append(('banniere',)))
    store.x("INSERT INTO sessions(jeton, utilisateur, cree, vu, role, csrf) VALUES('j', 'kbmc-admin', 0, 9e9, 'admin', 'c')")
    code = ctl.reset_admin()
    assert re.fullmatch(r'[0-9A-F]{4}(-[0-9A-F]{4}){3}', code)
    assert gestes[0] == ('is-active', '--quiet', 'kbmc.service') and ('stop', 'kbmc.service') in gestes
    assert gestes[-1] == ('start', 'kbmc.service') and ('banniere',) in gestes
    from kbmc.engine import Appliance
    a2 = Appliance(app.dossier)
    assert a2.config.admin.password_hash is None and a2.secrets.admin_totp is None
    assert store.q('SELECT * FROM sessions') == []
    assert store.q("SELECT acteur FROM audit WHERE action='admin.reset'")[-1]['acteur'] == 'console'
    assert ctl.enroll_code(False) == code
    del c


def test_ctl_root_requis(monkeypatch, capsys):
    monkeypatch.setattr(os, 'geteuid', lambda: 1000)
    assert ctl.main(['reset-admin']) == 1
    assert ctl.main(['version']) == 0 and 'kbmc ' in capsys.readouterr().out
