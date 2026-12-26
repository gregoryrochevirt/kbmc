"""Administration commune des applis locales : rôles, jetons d'API, Keycloak (OIDC, fournisseur local de test),
Active Directory (liaison simulée), audit chaîné, assistant /api/v1/setup, Système, Mises à jour, révisions,
Alertes (SMTP de test), Journaux (syslog UDP de test, paquet de support), routes /api/v1."""
import base64
import http.server
import io
import json
import os
import socket
import socketserver
import tarfile
import threading
import time
import types
import urllib.parse

import pytest
from fastapi.testclient import TestClient

from kbmc import acces, admin, alertes, annuaire, configfile as cf, crypto, maj, store, systeme

MDP = 'motdepasse-essai-12'


def etat_service(**k):
    return types.SimpleNamespace(**{'ip_admin': '127.0.0.1', 'erreurs': [], 'ecoutes': {}, 'reseau_bmc': lambda: None,
                                    **k})


def ouvrir(app, nom='kbmc-admin', mdp=MDP, etat=None):
    c = TestClient(admin.creer(app, etat or etat_service()), base_url='https://testserver')
    r = c.post('/api/v1/auth/login', json={'username': nom, 'password': mdp})
    assert r.status_code == 200, r.text
    c.headers['X-Kbmc'] = r.json()['csrf']
    return c


def ajouter_compte(adm, nom, role):
    r = adm.post('/api/v1/access/local', json={'utilisateur': nom, 'role': role, 'mot_de_passe': MDP})
    assert r.status_code == 200, r.text


# ------------------------------------------------------------------------------------------------ rôles
def test_roles_et_alias_viewer(adm, app):
    assert cf.LocalUser(username='ancien', role='viewer').role == 'reader'
    ajouter_compte(adm, 'lecteur', 'reader')
    ajouter_compte(adm, 'operateur', 'operator')
    lec, op = ouvrir(app, 'lecteur'), ouvrir(app, 'operateur')
    assert lec.get('/api/etat').status_code == 200
    assert lec.get('/api/v1/audit').status_code == 200
    r = lec.delete('/api/bmcs/srv-02')
    assert r.status_code == 403 and r.json()['detail'] == 'réservé aux opérateurs et administrateurs'
    assert op.get('/api/v1/access').status_code == 403                     # Accès & sécurité : admin
    assert op.delete('/api/bmcs/srv-02').status_code == 200                 # BMC simulées : opérateur
    assert lec.get('/api/v1/me').json()['role'] == 'reader'


def test_erreur_cle_et_detail(app, adm):
    c = TestClient(admin.creer(app, etat_service()), base_url='https://testserver')
    r = c.post('/api/v1/auth/login', json={'username': 'kbmc-admin', 'password': 'faux-mot-de-passe'})
    assert r.status_code == 401
    assert r.json()['key'] == 'auth.refused' and r.json()['detail'] == acces.REFUS
    r = c.post('/api/v1/auth/login', json={'username': 'kbmc-admin', 'password': 'faux'},
               headers={'Accept-Language': 'en'})
    assert r.json()['erreur'] == 'Invalid user name, password or code.'
    a = store.q("SELECT * FROM audit WHERE action='auth.refus' ORDER BY id DESC LIMIT 1")[0]
    assert a['resultat'] == 'echec' and a['methode'] == 'local'


def test_alias_v1(adm):
    assert adm.get('/api/v1/about').json()['licence'] == 'AGPL-3.0-or-later'
    assert adm.get('/api/v1/me').json()['methode'] == 'local'
    assert adm.get('/api/v1/auth/methods').json()['utilisateur'] == 'kbmc-admin'
    assert adm.get('/api/v1/config/schema').status_code == 200
    assert adm.get('/api/v1/ports').status_code == 200
    assert adm.get('/api/v1/access/local').json()[0]['utilisateur'] == 'kbmc-admin'


# ------------------------------------------------------------------------------------------------ jetons d'API
def test_jetons_api(adm, app):
    r = adm.post('/api/v1/access/tokens', json={'name': 'supervision', 'role': 'reader', 'days': 30})
    assert r.status_code == 200, r.text
    j = r.json()
    assert j['valeur'].startswith('kbmc_')
    liste = adm.get('/api/v1/access/tokens').json()
    assert 'valeur' not in liste[0] and 'empreinte' not in liste[0]
    assert j['valeur'] not in json.dumps(store.q('SELECT * FROM jetons'))           # empreinte seule gardée
    c = TestClient(admin.creer(app, etat_service()), base_url='https://testserver')
    h = {'Authorization': f'Bearer {j["valeur"]}'}
    assert c.get('/api/etat', headers=h).status_code == 200
    assert c.delete('/api/bmcs/srv-02', headers=h).status_code == 403                # lecture seule
    a = store.q("SELECT * FROM audit ORDER BY id DESC LIMIT 1")[0]
    assert adm.delete(f'/api/v1/access/tokens/{j["id"]}').status_code == 200
    assert c.get('/api/etat', headers=h).status_code == 401
    assert c.get('/api/etat', headers={'Authorization': 'Bearer kbmc_faux'}).status_code == 401
    assert a is not None


def test_jeton_operateur_methode_audit(adm, app):
    j = adm.post('/api/v1/access/tokens', json={'name': 'ci', 'role': 'operator'}).json()
    c = TestClient(admin.creer(app, etat_service()), base_url='https://testserver')
    assert c.delete('/api/bmcs/srv-02', headers={'Authorization': f'Bearer {j["valeur"]}'}).status_code == 200
    a = store.q("SELECT * FROM audit ORDER BY id DESC LIMIT 1")[0]
    assert a['methode'] == 'token' and a['acteur'] == 'jeton:ci'


# ------------------------------------------------------------------------------------------------ audit
def test_audit_chaine_et_filtres(adm):
    assert adm.get('/api/v1/audit/verify').json()['ok'] is True
    n = adm.get('/api/v1/audit/verify').json()['entrees']
    assert n > 2
    assert all(x['action'] in ('auth.login', 'auth.logout', 'auth.refus')
               for x in adm.get('/api/v1/audit?filtre=connexions').json())
    assert all(x['resultat'] == 'ok' for x in adm.get('/api/v1/audit?filtre=ok').json())
    i = store.q('SELECT id FROM audit ORDER BY id LIMIT 1 OFFSET 1')[0]['id']
    store.x("UPDATE audit SET acteur='pirate' WHERE id=?", (i,))
    v = adm.get('/api/v1/audit/verify').json()
    assert v == {'ok': False, 'entrees': 1, 'rupture': i}


# ------------------------------------------------------------------------------------------------ Accès & sécurité
def test_access_oidc_ad_secrets_jamais_relus(adm, app):
    r = adm.put('/api/v1/access/oidc', json={'enabled': True, 'issuer': 'https://sso.exemple.lan/realms/exemple',
                                            'client_id': 'kbmc', 'client_secret': 'secret-du-client'})
    assert r.status_code == 200, r.text
    assert r.json()['oidc']['secret_defini'] is True and 'secret-du-client' not in r.text
    assert app.secrets.oidc_client_secret == 'secret-du-client'
    assert r.json()['oidc']['groups_admin'] == ['dl-kbmc-fc']
    r = adm.put('/api/v1/access/ad', json={'enabled': True, 'servers': ['ldaps://dc01.exemple.lan:636'],
                                          'base_dn': 'DC=exemple,DC=lan', 'bind_user': 'svc-kbmc@exemple.lan',
                                          'bind_password': 'liaison-secrete'})
    assert r.status_code == 200, r.text
    assert 'liaison-secrete' not in r.text and app.secrets.ad_bind_password == 'liaison-secrete'
    assert adm.put('/api/v1/access/ad', json={'servers': ['http://dc01']}).status_code == 400
    assert adm.put('/api/v1/access/oidc', json={'enabled': True, 'issuer': ''}).status_code == 400
    # secret inchangé quand le champ est vide
    adm.put('/api/v1/access/oidc', json={'client_secret': ''})
    assert app.secrets.oidc_client_secret == 'secret-du-client'
    # la configuration exportée sans phrase ne contient aucun secret
    assert 'liaison-secrete' not in adm.post('/api/config/export', json={}).text


def test_role_des_groupes():
    o = cf.Oidc()
    assert annuaire.role_des_groupes(['/dl-kbmc-ro'], o) == 'reader'
    assert annuaire.role_des_groupes(['/Groupes/DL-KBMC-RW', 'dl-kbmc-ro'], o) == 'operator'
    assert annuaire.role_des_groupes(['dl-kbmc-fc', 'dl-kbmc-ro'], o) == 'admin'
    assert annuaire.role_des_groupes(['gg-autre'], o) is None


def test_connexion_ad(adm, app, monkeypatch):
    adm.put('/api/v1/access/ad', json={'enabled': True, 'servers': ['ldaps://dc01.exemple.lan:636'],
                                       'base_dn': 'DC=exemple,DC=lan', 'bind_user': 'svc', 'bind_password': 'x'})
    vus = []

    def faux(c, liaison, nom, mdp):
        vus.append((liaison, nom))
        if mdp != 'mdp-ad-correct':
            raise annuaire.ErreurAcces(401, acces.REFUS)
        return 'jdupont', ['dl-kbmc-rw', 'Utilisateurs du domaine']
    monkeypatch.setattr(annuaire, 'ad_authentifier', faux)
    c = TestClient(admin.creer(app, etat_service()), base_url='https://testserver')
    assert c.post('/api/v1/auth/login', json={'username': 'EXEMPLE\\jdupont', 'password': 'faux'}).status_code == 401
    r = c.post('/api/v1/auth/login', json={'username': 'EXEMPLE\\jdupont', 'password': 'mdp-ad-correct'})
    assert r.status_code == 200 and r.json()['role'] == 'operator'
    c.headers['X-Kbmc'] = r.json()['csrf']
    m = c.get('/api/v1/me').json()
    assert m['methode'] == 'ad' and m['utilisateur'] == 'jdupont' and m['local'] is False
    assert vus[0] == ('x', 'EXEMPLE\\jdupont')
    a = store.q("SELECT * FROM audit WHERE action='auth.login' ORDER BY id DESC LIMIT 1")[0]
    assert a['methode'] == 'ad'


class FournisseurOidc:
    """Keycloak minimal : découverte, JWKS, échange du code (id_token RS256 signé)."""

    def __init__(self, groupes):
        from cryptography.hazmat.primitives.asymmetric import rsa
        self.cle = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.groupes = groupes
        self.recu = {}
        fo = self

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def repondre(self, d):
                b = json.dumps(d).encode()
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def do_GET(self):
                if self.path.endswith('/.well-known/openid-configuration'):
                    self.repondre({'issuer': fo.issuer, 'authorization_endpoint': fo.issuer + '/auth',
                                   'token_endpoint': fo.issuer + '/token', 'jwks_uri': fo.issuer + '/certs',
                                   'end_session_endpoint': fo.issuer + '/logout'})
                elif self.path.endswith('/certs'):
                    import jwt
                    k = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(fo.cle.public_key()))
                    k.update({'kid': 'k1', 'use': 'sig', 'alg': 'RS256'})
                    self.repondre({'keys': [k]})

            def do_POST(self):
                import jwt
                n = int(self.headers['Content-Length'])
                fo.recu = dict(urllib.parse.parse_qsl(self.rfile.read(n).decode()))
                t = int(time.time())
                idt = jwt.encode({'iss': fo.issuer, 'aud': 'kbmc', 'sub': 'u1', 'preferred_username': 'marie',
                                  'groups': fo.groupes, 'iat': t, 'exp': t + 300}, fo.cle, algorithm='RS256',
                                 headers={'kid': 'k1'})
                self.repondre({'id_token': idt, 'access_token': 'a'})
        self.srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H)
        self.issuer = f'http://127.0.0.1:{self.srv.server_address[1]}/realms/exemple'
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()


def test_connexion_keycloak_pkce(adm, app):
    fo = FournisseurOidc(['/dl-kbmc-fc'])
    try:
        adm.put('/api/v1/access/oidc', json={'enabled': True, 'issuer': fo.issuer, 'client_secret': 'sc'})
        assert adm.post('/api/v1/access/oidc/test').json()['emetteur'] == fo.issuer
        c = TestClient(admin.creer(app, etat_service()), base_url='https://testserver', follow_redirects=False)
        r = c.get('/auth/oidc')
        assert r.status_code == 303
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(r.headers['location']).query))
        assert q['code_challenge_method'] == 'S256' and q['redirect_uri'] == 'https://testserver/auth/callback'
        r = c.get('/auth/callback', params={'code': 'c1', 'state': q['state']})
        assert r.status_code == 303 and r.headers['location'] == '/'
        assert fo.recu['client_secret'] == 'sc' and fo.recu['code_verifier']
        import hashlib
        defi = base64.urlsafe_b64encode(hashlib.sha256(fo.recu['code_verifier'].encode()).digest()).decode().rstrip('=')
        assert defi == q['code_challenge']
        m = c.get('/api/v1/me').json()
        assert m == {**m, 'utilisateur': 'marie', 'role': 'admin', 'methode': 'oidc'}
        # état rejoué : refusé
        r = c.get('/auth/callback', params={'code': 'c1', 'state': q['state']})
        assert 'oidc_erreur' in r.headers['location']
    finally:
        fo.srv.shutdown()


def test_keycloak_sans_groupe_refuse(adm, app):
    fo = FournisseurOidc(['/gg-autre'])
    try:
        adm.put('/api/v1/access/oidc', json={'enabled': True, 'issuer': fo.issuer, 'client_secret': 'sc'})
        c = TestClient(admin.creer(app, etat_service()), base_url='https://testserver', follow_redirects=False)
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(c.get('/auth/oidc').headers['location']).query))
        r = c.get('/auth/callback', params={'code': 'c1', 'state': q['state']})
        assert 'oidc_erreur' in r.headers['location'] and c.get('/api/v1/me').status_code == 401
    finally:
        fo.srv.shutdown()


# ------------------------------------------------------------------------------------------------ assistant v1
def test_assistant_v1(app):
    cfg, sec = app.copie()
    cfg.admin.password_hash = None
    app.enregistrer(cfg, sec, 'test', 'test.sans_compte')
    c = TestClient(admin.creer(app, etat_service()), base_url='https://testserver')
    st = c.get('/api/v1/setup/status').json()
    assert st['needs_enrollment'] and st['steps'] == ['code', 'restore', 'account', 'totp', 'machine', 'access', 'backup', 'done']
    assert c.post('/api/v1/setup/start', json={'code': 'AAAA-AAAA-AAAA-AAAA'}).status_code == 403
    j = c.post('/api/v1/setup/start', json={'code': acces.code_enrolement(app.dossier)}).json()['session']
    r = c.post('/api/v1/setup/account', json={'session': j, 'username': 'chef-lab', 'password': MDP, 'totp': True})
    assert r.status_code == 200 and r.json()['otpauth'].startswith('otpauth://totp/')
    assert '<svg' in r.json()['qr_svg'] and app.config.admin.password_hash is None
    sec_totp = r.json()['totp_secret']
    assert c.post('/api/v1/setup/totp', json={'session': j, 'code': '000000'}).status_code == 400
    r = c.post('/api/v1/setup/totp', json={'session': j, 'code': crypto.totp_code(sec_totp)})
    assert r.status_code == 200, r.text
    c.headers['X-Kbmc'] = r.json()['csrf']
    assert app.config.admin.username == 'chef-lab' and app.secrets.admin_totp == sec_totp
    assert c.get('/api/v1/me').json()['assistant'] is True
    assert c.put('/api/v1/setup/machine', json={'hostname': 'kbmc-lab', 'timezone': 'Europe/Paris',
                                                'ntp': ['pool.ntp.org']}).status_code == 200
    assert app.config.system.hostname == 'kbmc-lab'
    assert c.put('/api/v1/setup/access', json={'oidc': {'issuer': 'https://sso.exemple.lan/realms/exemple'}}
                 ).status_code == 200
    assert c.post('/api/v1/setup/finish').status_code == 200
    assert c.get('/api/v1/me').json()['assistant'] is False
    assert not os.path.exists(os.path.join(app.dossier, acces.FICHIER_CODE))


def test_assistant_pas_apres_mise_a_jour(adm):
    """0.3.1 : appliance déjà enrôlée (0.2.0, ou 0.3.0 sans « Terminé ») puis mise à jour : clé absente ou ancienne
    clé assistant-fini à null → l'assistant ne réapparaît pas ; il ne s'affiche que juste après la création du compte."""
    for ancien in (None, 'null'):
        store.x('DELETE FROM kv WHERE cle IN (?, ?)', (acces.ASSISTANT, 'assistant-fini'))
        if ancien:
            store.kv_set('assistant-fini', None)
        assert adm.get('/api/v1/me').json()['assistant'] is False


# ------------------------------------------------------------------------------------------------ Système
def test_systeme(adm, app):
    r = adm.get('/api/v1/system').json()
    assert r['machine']['version'] and r['reglages']['hostname'] == app.config.system.hostname
    assert adm.put('/api/v1/system/host', json={'hostname': 'kbmc-02', 'ntp': ['ntp.exemple.lan']}).status_code == 200
    assert app.config.system.hostname == 'kbmc-02' and app.config.system.ntp == ['ntp.exemple.lan']
    assert adm.put('/api/v1/system/host', json={'hostname': 'nom invalide'}).status_code == 400
    r = adm.put('/api/v1/system/network', json={'mode': 'static', 'address': '192.0.2.10/24', 'gateway': '192.0.2.254',
                                              'dns': ['192.0.2.53'], 'search': ['exemple.lan']})
    assert r.status_code == 200 and app.config.network.admin.address == '192.0.2.10/24'


def test_certificat_import_et_autosigne(adm, app):
    cert, cle = crypto.certificat_autosigne('kbmc-importe', None, ['kbmc-importe'])
    autre, _ = crypto.certificat_autosigne('autre', None, ['autre'])
    assert adm.put('/api/v1/system/tls', json={'cert': autre, 'key': cle}).status_code == 400
    r = adm.put('/api/v1/system/tls', json={'cert': cert, 'key': cle})
    assert r.status_code == 200 and 'kbmc-importe' in r.json()['certificat']['sujet']
    d = json.load(open(os.path.join(app.dossier, systeme.DEMANDE)))
    assert d['action'] == 'restart'
    assert oct(os.stat(os.path.join(app.dossier, 'tls', 'admin.key')).st_mode & 0o777) == '0o600'
    assert 'kbmc-importe' in adm.get('/api/v1/system/tls').json()['sujet']
    r = adm.post('/api/v1/system/tls/selfsigned')
    assert r.status_code == 200 and app.config.system.hostname in r.json()['certificat']['sujet']


def test_alimentation_reauth(adm, app):
    r = adm.post('/api/v1/system/power', json={'action': 'reboot'})
    assert r.status_code == 401 and r.json()['key'] == 'auth.reauth'
    assert not os.path.exists(os.path.join(app.dossier, systeme.DEMANDE))
    assert adm.post('/api/v1/system/power', json={'action': 'reboot', 'password': 'faux'}).status_code == 401
    assert adm.post('/api/v1/system/power', json={'action': 'formater', 'password': MDP}).status_code == 400
    assert adm.post('/api/v1/system/power', json={'action': 'poweroff', 'password': MDP}).status_code == 200
    assert json.load(open(os.path.join(app.dossier, systeme.DEMANDE)))['action'] == 'poweroff'


# ------------------------------------------------------------------------------------------------ Mises à jour
def archive(version, membres=None, nom=None):
    b = io.BytesIO()
    with tarfile.open(fileobj=b, mode='w:gz') as t:
        for chemin, texte in (membres or {f'kbmc-{version}/kbmc/__init__.py': f"VERSION = '{version}'\n",
                                          f'kbmc-{version}/LICENSE': 'AGPL'}).items():
            d = texte.encode()
            ti = tarfile.TarInfo(chemin)
            ti.size = len(d)
            t.addfile(ti, io.BytesIO(d))
    return b.getvalue()


def test_controle_archive(tmp_path):
    f = tmp_path / 'a.tar.gz'
    f.write_bytes(archive('9.0.0'))
    assert maj.controler_archive(str(f)) == '9.0.0'
    for mauvais in ({'kbmc-9.0.0/../x': 'x'}, {'kbmc-9.0.0/etc/passwd': 'x'},
                    {'kbmc-9.0.0/kbmc/__init__.py': "VERSION = '1.0.0'\n"}, {'autre/kbmc/__init__.py': 'x'}):
        f.write_bytes(archive('9.0.0', mauvais))
        with pytest.raises(maj.ErreurMaj):
            maj.controler_archive(str(f))


def test_mise_a_jour_fichier_depose(adm, app):
    assert adm.get('/api/v1/updates').json()['installee']
    assert adm.put('/api/v1/updates/source', json={'source': 'file'}).status_code == 200
    r = adm.post('/api/v1/updates/upload', content=archive('9.0.0'), headers={'Content-Type': 'application/gzip'})
    assert r.status_code == 200, r.text
    assert r.json()['version'] == '9.0.0'
    assert adm.post('/api/v1/updates/apply', json={}).json()['key'] == 'auth.reauth'
    r = adm.post('/api/v1/updates/apply', json={'password': MDP})
    assert r.status_code == 200, r.text
    d = json.load(open(os.path.join(app.dossier, systeme.DEMANDE)))
    assert d['action'] == 'update' and d['sha256'] == r.json()['sha256'] and d['archive'].endswith('kbmc-9.0.0.tar.gz')
    assert adm.post('/api/v1/updates/upload', content=b'pas une archive').status_code == 400


def test_mise_a_jour_serveur_http(adm, app, tmp_path):
    import hashlib
    d = tmp_path / 'depot'
    d.mkdir()
    a = archive('9.1.0')
    (d / 'kbmc-9.1.0.tar.gz').write_bytes(a)
    (d / 'SHA256SUMS').write_text(f'{hashlib.sha256(a).hexdigest()}  kbmc-9.1.0.tar.gz\n')
    (d / 'latest.json').write_text(json.dumps({'version': '9.1.0', 'notes': 'Notes 9.1.0'}))

    class H(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *x, **k):
            super().__init__(*x, directory=str(d), **k)

        def log_message(self, *x):
            pass
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        assert adm.put('/api/v1/updates/source', json={'source': 'http'}).status_code == 400     # URL requise
        adm.put('/api/v1/updates/source', json={'source': 'http', 'url': f'http://127.0.0.1:{srv.server_address[1]}'})
        r = adm.post('/api/v1/updates/check').json()
        assert r['version'] == '9.1.0' and r['disponible'] is True and r['notes'] == 'Notes 9.1.0'
        r = adm.post('/api/v1/updates/apply', json={'password': MDP})
        assert r.status_code == 200, r.text
        (d / 'SHA256SUMS').write_text('0' * 64 + '  kbmc-9.1.0.tar.gz\n')
        assert adm.post('/api/v1/updates/apply', json={'password': MDP}).status_code == 502
    finally:
        srv.shutdown()


# ------------------------------------------------------------------------------------------------ révisions
def test_revisions(adm):
    adm.put('/api/v1/system/host', json={'hostname': 'kbmc-rev'})
    r = adm.get('/api/v1/config/revisions').json()
    assert r[0]['action'] == 'system.host' and r[0]['auteur'] == 'kbmc-admin'
    y = adm.get(f'/api/v1/config/revisions/{r[0]["id"]}').text
    assert 'kbmc-rev' in y and 'password' not in y.lower().replace('password_hash', '')
    assert 'kbmc-rev' in adm.get('/api/v1/config/export').text


# ------------------------------------------------------------------------------------------------ alertes
class SmtpFactice(socketserver.ThreadingTCPServer):
    allow_reuse_address = True

    def __init__(self):
        self.messages = []
        srv = self

        class H(socketserver.StreamRequestHandler):
            def handle(self):
                self.wfile.write(b'220 test\r\n')
                donnees = None
                while True:
                    l = self.rfile.readline()
                    if not l:
                        return
                    if donnees is not None:
                        if l == b'.\r\n':
                            srv.messages.append(b''.join(donnees).decode())
                            donnees = None
                            self.wfile.write(b'250 ok\r\n')
                        else:
                            donnees.append(l)
                        continue
                    c = l[:4].upper()
                    if c in (b'EHLO', b'HELO'):
                        self.wfile.write(b'250 test\r\n')
                    elif c == b'DATA':
                        donnees = []
                        self.wfile.write(b'354 go\r\n')
                    elif c == b'QUIT':
                        self.wfile.write(b'221 bye\r\n')
                        return
                    else:
                        self.wfile.write(b'250 ok\r\n')
        super().__init__(('127.0.0.1', 0), H)
        threading.Thread(target=self.serve_forever, daemon=True).start()


def test_alertes_essai_et_problemes(adm, app):
    smtp = SmtpFactice()
    try:
        assert adm.put('/api/v1/alerts', json={'enabled': True, 'host': '127.0.0.1'}).status_code == 400
        r = adm.put('/api/v1/alerts', json={'enabled': True, 'provider': 'relay', 'host': '127.0.0.1',
                                           'port': smtp.server_address[1], 'security': 'none',
                                           'sender': 'kbmc@exemple.lan', 'recipients': ['ops@exemple.lan']})
        assert r.status_code == 200, r.text
        assert adm.post('/api/v1/alerts/test', json={}).status_code == 200
        assert 'Subject: [kbmc' in smtp.messages[-1] and 'ops@exemple.lan' in smtp.messages[-1]
        g = adm.get('/api/v1/alerts').json()
        assert g['fournisseurs']['m365']['host'] == 'smtp.office365.com' and g['secret_defini'] is False
        etat = etat_service(erreurs=[{'ts': time.time(), 'objet': 'srv-01', 'message': 'écoute 443 impossible'}])
        v = alertes.Veilleur(store)
        v.tick(app, etat)
        v.tick(app, etat)                                   # même problème : un seul e-mail par heure
        assert sum('Problem' in m for m in smtp.messages) == 1 and 'srv-01' in smtp.messages[-1]
    finally:
        smtp.shutdown()


# ------------------------------------------------------------------------------------------------ journaux
def test_syslog_udp_et_audit(app):
    cfg, sec = app.copie()
    cfg.admin.password_hash = crypto.hash_password(MDP)
    app.enregistrer(cfg, sec, 'test', 'test.admin')
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(('127.0.0.1', 0))
    s.settimeout(5)
    sl = alertes.Syslog()
    etat = etat_service(syslog=sl, tampon=alertes.Tampon(sl))
    c = ouvrir(app, etat=etat)
    r = c.put('/api/v1/logs/syslog', json={'enabled': True, 'host': '127.0.0.1', 'port': s.getsockname()[1],
                                           'protocol': 'udp'})
    assert r.status_code == 200, r.text
    assert c.post('/api/v1/logs/syslog/test').status_code == 200
    t = s.recv(4096).decode()
    assert t.startswith('<134>1 ') and ' kbmc ' in t and ' test - ' in t
    sl.configurer(app.config.syslog)
    store.AUDIT_ECOUTEURS.append(lambda r: sl.envoyer(5, 'audit', alertes.ligne_audit(r)))
    try:
        store.audit('essai', 'config.test')
        t = s.recv(4096).decode()
        assert t.startswith('<133>1 ') and '"config.test"' in t
    finally:
        store.AUDIT_ECOUTEURS.clear()
        s.close()
    assert c.put('/api/v1/logs/syslog', json={'enabled': True, 'host': 'a b'}).status_code == 400


def test_paquet_support(adm):
    r = adm.get('/api/v1/logs/bundle')
    assert r.status_code == 200
    t = tarfile.open(fileobj=io.BytesIO(r.content), mode='r:gz')
    noms = t.getnames()
    assert 'kbmc-support/config-sans-secrets.yaml' in noms and 'kbmc-support/audit.json' in noms
    assert b'calvin' not in t.extractfile('kbmc-support/config-sans-secrets.yaml').read()


# ------------------------------------------------------------------------------------------------ kbmc-ctl action
def test_ctl_action(tmp_path, monkeypatch):
    from kbmc import ctl
    monkeypatch.setattr(ctl, 'DATA', str(tmp_path))
    gestes = []
    monkeypatch.setattr(ctl, '_systemctl', lambda *a: gestes.append(a))
    assert ctl.action() == 'aucune demande'
    systeme.demander(str(tmp_path), 'reboot')
    assert ctl.action() == 'reboot' and gestes == [('reboot',)]
    assert not os.path.exists(tmp_path / systeme.DEMANDE)
    (tmp_path / systeme.DEMANDE).write_text(json.dumps({'action': 'poweroff', 'ts': time.time() - 3600}))
    assert ctl.action().startswith('demande refusée') and len(gestes) == 1          # demande trop ancienne
    (tmp_path / systeme.DEMANDE).write_text(json.dumps({'action': 'rm -rf /', 'ts': time.time()}))
    assert ctl.action().startswith('demande refusée')
    with pytest.raises(ValueError):
        systeme.demander(str(tmp_path), 'formater')
    # mise à jour : archive hors du dossier des mises à jour refusée, résultat écrit
    (tmp_path / 'maj').mkdir()
    monkeypatch.setattr(ctl, '_proprietaire', lambda: None)
    systeme.demander(str(tmp_path), 'update', archive='/etc/passwd', sha256='0' * 64)
    r = json.loads(ctl.action())
    assert r['ok'] is False and 'hors du dossier' in r['erreur']
    assert json.load(open(tmp_path / 'maj' / 'resultat.json'))['ok'] is False
