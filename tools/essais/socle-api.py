#!/usr/bin/env python3
"""Essai réel de l'administration commune (API /api/v1) contre une appliance déployée.

  socle-api.py URL UTILISATEUR MDP [--syslog HOTE:PORT] [--smtp HOTE:PORT] [--maj [ARCHIVE]] [--tls]

Connexion (code TOTP calculé depuis $KBMC_TOTP_FICHIER si le compte en a un), puis : rôles et routes /api/v1,
jeton d'API (création, usage Bearer, révocation), Système, révisions, Journal d'audit (filtres, vérification de la
chaîne), syslog distant (message d'essai vers HOTE:PORT en UDP), alertes (e-mail d'essai vers un SMTP sans TLS
HOTE:PORT), paquet de support ; --maj : archive ARCHIVE (sinon l'archive du code source servie par l'appliance)
déposée puis installée par root (même version, « force ») ; --tls : certificat autosigné régénéré. Ces deux options
relancent le service : le script s'arrête après la demande, une nouvelle exécution sans elles relit le résultat de
l'installation et l'empreinte du certificat servi. Aucun secret affiché.
"""
import io
import json
import os
import ssl
import sys
import tarfile
import urllib.error
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
from kbmc import crypto  # noqa: E402

URL, UTIL, MDP = sys.argv[1].rstrip('/'), sys.argv[2], sys.argv[3]
OPTS = sys.argv[4:]
CTX = ssl._create_unverified_context()


def opt(nom):
    i = OPTS.index(nom) + 1 if nom in OPTS else len(OPTS)
    return OPTS[i] if i < len(OPTS) else None


class Client:
    def __init__(self):
        self.cookie, self.csrf, self.bearer = '', '', ''

    def req(self, m, p, corps=None, brut=None, entetes=None):
        h = {'X-Kbmc': self.csrf, **(entetes or {})}
        if self.cookie:
            h['Cookie'] = self.cookie
        if self.bearer:
            h = {'Authorization': f'Bearer {self.bearer}'}
        data = brut
        if corps is not None:
            data, h['Content-Type'] = json.dumps(corps).encode(), 'application/json'
        r = urllib.request.Request(URL + p, data=data, method=m, headers=h)
        try:
            with urllib.request.urlopen(r, context=CTX, timeout=60) as x:
                c = x.headers.get('Set-Cookie')
                if c:
                    self.cookie = c.split(';')[0]
                b = x.read()
                return x.status, (json.loads(b) if x.headers.get_content_type() == 'application/json' else b)
        except urllib.error.HTTPError as e:
            b = e.read()
            try:
                return e.code, json.loads(b)
            except ValueError:
                return e.code, b


def ok(cond, texte):
    print(('ok   ' if cond else 'ÉCHEC ') + texte)
    if not cond:
        sys.exit(1)


def connexion(c):
    s, r = c.req('POST', '/api/v1/auth/login', {'username': UTIL, 'password': MDP})
    if s == 401 and r.get('totp_requis'):
        f = os.environ.get('KBMC_TOTP_FICHIER')
        ok(bool(f), 'code TOTP exigé (KBMC_TOTP_FICHIER)')
        s, r = c.req('POST', '/api/v1/auth/login', {'username': UTIL, 'password': MDP,
                                                    'code': crypto.totp_code(open(f).read().strip())})
    ok(s == 200, f'connexion {UTIL} : HTTP {s}')
    c.csrf = r['csrf']


def main():
    c = Client()
    connexion(c)
    s, moi = c.req('GET', '/api/v1/me')
    ok(moi['role'] == 'admin' and moi['methode'] == 'local', f'me : rôle {moi["role"]}, méthode {moi["methode"]}')
    for p in ('/api/v1/about', '/api/v1/access', '/api/v1/system', '/api/v1/updates', '/api/v1/alerts',
              '/api/v1/logs/syslog', '/api/v1/audit', '/api/v1/config/revisions', '/api/v1/settings',
              '/api/v1/ports', '/api/v1/setup/status', '/api/moi', '/api/comptes'):
        s, _ = c.req('GET', p)
        ok(s == 200, f'GET {p} : {s}')
    s, sy = c.req('GET', '/api/v1/system')
    m = sy['machine']
    ok(bool(m['systeme']) and m['version'], f'système : {m["hostname"]}, {m["systeme"]}, kbmc {m["version"]}, '
       f'heure synchronisée {m["synchronisee"]}')
    empreinte = sy['certificat']['empreinte_sha256']
    print('     certificat :', sy['certificat']['sujet'], empreinte[:23], '…')

    # jeton d'API
    s, j = c.req('POST', '/api/v1/access/tokens', {'name': 'essai-socle', 'role': 'reader', 'days': 1})
    ok(s == 200 and j['valeur'].startswith('kbmc_'), 'jeton créé (valeur non affichée)')
    t = Client()
    t.bearer = j['valeur']
    s, _ = t.req('GET', '/api/etat')
    ok(s == 200, f'jeton Bearer en lecture : {s}')
    s, _ = t.req('DELETE', '/api/bmcs/inexistante')
    ok(s == 403, f'jeton lecture refusé en écriture : {s}')
    s, _ = c.req('DELETE', f'/api/v1/access/tokens/{j["id"]}')
    s, _ = t.req('GET', '/api/etat')
    ok(s == 401, f'jeton révoqué : {s}')

    # ré-authentification exigée
    s, r = c.req('POST', '/api/v1/system/power', {'action': 'reboot'})
    ok(s == 401 and r.get('key') == 'auth.reauth', f'alimentation sans ré-authentification : {s} {r.get("key")}')

    # syslog
    sl = opt('--syslog')
    if sl:
        h, p = sl.rsplit(':', 1)
        s, _ = c.req('PUT', '/api/v1/logs/syslog', {'enabled': True, 'host': h, 'port': int(p), 'protocol': 'udp'})
        ok(s == 200, 'syslog distant enregistré')
        s, r = c.req('POST', '/api/v1/logs/syslog/test')
        ok(s == 200, f'message d\'essai syslog vers {sl} : {s} {r}')
    # alertes
    sm = opt('--smtp')
    if sm:
        h, p = sm.rsplit(':', 1)
        s, r = c.req('PUT', '/api/v1/alerts', {'enabled': True, 'provider': 'relay', 'host': h, 'port': int(p),
                                              'security': 'none', 'sender': 'kbmc@exemple.lan',
                                              'recipients': ['ops@exemple.lan']})
        ok(s == 200, f'alertes enregistrées : {s} {r if s != 200 else ""}')
        s, r = c.req('POST', '/api/v1/alerts/test', {})
        ok(s == 200, f'e-mail d\'essai vers {sm} : {s} {r}')

    # paquet de support
    s, b = c.req('GET', '/api/v1/logs/bundle')
    noms = tarfile.open(fileobj=io.BytesIO(b), mode='r:gz').getnames() if s == 200 else []
    ok('kbmc-support/service.log' in noms, f'paquet de support : {len(noms)} fichiers, {len(b)} octets')

    # mise à jour réelle (archive du code source servie par l'appliance, réinstallée par root)
    if '--maj' in OPTS:
        if opt('--maj') and not opt('--maj').startswith('--'):
            arch = open(opt('--maj'), 'rb').read()
            print(f'     archive {opt("--maj")} : {len(arch)} octets')
        else:
            s, ap = c.req('GET', '/api/v1/about')
            s, arch = c.req('GET', ap['source_url'])
            ok(s == 200, f'archive source {ap["source_url"]} : {len(arch)} octets')
        s, r = c.req('PUT', '/api/v1/updates/source', {'source': 'file'})
        s, dep = c.req('POST', '/api/v1/updates/upload', brut=arch, entetes={'Content-Type': 'application/gzip'})
        ok(s == 200, f'archive déposée : {dep.get("version") if s == 200 else dep}')
        s, r = c.req('POST', '/api/v1/updates/apply', {'password': MDP, 'force': True,
                                                       **({'code': crypto.totp_code(open(os.environ['KBMC_TOTP_FICHIER']).read().strip())}
                                                          if os.environ.get('KBMC_TOTP_FICHIER') else {})})
        ok(s == 200, f'mise à jour demandée : {r}')
    if '--tls' in OPTS:
        s, r = c.req('POST', '/api/v1/system/tls/selfsigned')
        ok(s == 200, 'certificat autosigné régénéré : ' + r['certificat']['empreinte_sha256'][:23] + ' …')
    if '--maj' in OPTS or '--tls' in OPTS:
        print('     service relancé par root : relancer sans --maj / --tls pour relire résultat et certificat')
        return
    s, u = c.req('GET', '/api/v1/updates')
    print('     dernière installation :', u['resultat'])
    s, rev = c.req('GET', '/api/v1/config/revisions')
    ok(len(rev) > 0, f'révisions : {len(rev)} (dernière : {rev[0]["action"]})')
    s, au = c.req('GET', '/api/v1/audit?filtre=connexions')
    ok(all(x['action'].startswith('auth.') for x in au), f'audit filtré connexions : {len(au)} entrées')
    s, v = c.req('GET', '/api/v1/audit/verify')
    ok(v['ok'], f'chaîne d\'audit : {v}')


if __name__ == '__main__':
    main()
