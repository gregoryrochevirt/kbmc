#!/usr/bin/env python3
"""Essai réel de la sauvegarde de l'application (.kbak) contre une appliance déployée (API /api/v1/appbackup).

  sauvegarde-lab.py URL peupler                     compte local, jeton d'API, syslog, réglages propres à kbmc
  sauvegarde-lab.py URL regler TYPE HOTE CHEMIN [--partage P] [--export E] [--heure HH:MM] [--frequence F]
                                                   [--retention N] [--inactif]
                                                    sauvegarde planifiée (mot de passe : KBAK_DEST_PASSWORD,
                                                    phrase : KBAK_PHRASE), puis « Tester la destination »
  sauvegarde-lab.py URL lancer                      sauvegarde manuelle (envoyée à la destination)
  sauvegarde-lab.py URL statut                      état, sauvegardes locales et sur la destination
  sauvegarde-lab.py URL etat FICHIER.json           état comparable : configuration sans secrets, BMC, IP dédiées,
                                                    empreintes TLS (443) et SSH (22) de chaque BMC et de
                                                    l'administration, comptes, jetons, réglages, audit
  sauvegarde-lab.py - comparer A.json B.json        différences entre deux états (code retour 1 si différents)
  sauvegarde-lab.py URL restaurer-assistant TYPE HOTE CHEMIN NOM [--partage P] [--export E]
                                                    assistant de premier démarrage d'une appliance neuve : connexion
                                                    (mot de passe de l'OVF), étape « Restaurer une sauvegarde » depuis
                                                    la destination, puis connexion avec le compte restauré

Compte : KBMC_ADMIN_USER (défaut kbmc-admin), KBMC_ADMIN_PASSWORD ; code TOTP depuis KBMC_TOTP_SECRET si le compte en
a un. Aucun secret affiché. Aucune valeur du lab dans ce fichier : adresses et chemins en arguments.
"""
import base64
import hashlib
import http.cookiejar
import json
import os
import socket
import ssl
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
from kbmc import crypto  # noqa: E402

CTX = ssl._create_unverified_context()          # certificats autosignés de l'appliance d'essai


class Client:
    def __init__(self, url):
        self.url = url.rstrip('/')
        self.jar = http.cookiejar.CookieJar()
        self.ouv = urllib.request.build_opener(urllib.request.HTTPSHandler(context=CTX),
                                               urllib.request.HTTPCookieProcessor(self.jar))
        self.csrf = ''

    def req(self, m, p, corps=None, ok=(200,)):
        h = {'Content-Type': 'application/json', 'X-Kbmc': self.csrf, 'X-Kbmc-Langue': 'fr'}
        r = urllib.request.Request(self.url + p, method=m, headers=h,
                                   data=json.dumps(corps).encode() if corps is not None else None)
        try:
            with self.ouv.open(r, timeout=600) as x:
                b = x.read()
                return x.status, (json.loads(b or b'{}') if x.headers.get_content_type() == 'application/json' else b)
        except urllib.error.HTTPError as e:
            b = e.read()
            try:
                d = json.loads(b)
            except ValueError:
                d = b.decode(errors='replace')
            if e.code not in ok:
                sys.exit(f'{m} {p} : HTTP {e.code} {d}')
            return e.code, d

    def get(self, p):
        return self.req('GET', p)[1]

    def connecter(self, mdp=None):
        d = {'username': os.environ.get('KBMC_ADMIN_USER', 'kbmc-admin'),
             'password': mdp or os.environ['KBMC_ADMIN_PASSWORD']}
        if os.environ.get('KBMC_TOTP_SECRET'):
            d['totp'] = crypto.totp_code(os.environ['KBMC_TOTP_SECRET'])
        s, r = self.req('POST', '/api/v1/auth/login', d)
        self.csrf = r['csrf']
        return r


def opt(args, nom, defaut=None):
    return args[args.index(nom) + 1] if nom in args else defaut


def destination(args, type_, hote, chemin):
    d = {'type': type_, 'hote': hote, 'chemin': chemin}
    if type_ == 'smb':
        d.update(partage=opt(args, '--partage', ''), utilisateur=os.environ.get('KBAK_DEST_USER', ''))
    elif type_ == 'nfs':
        d['export'] = opt(args, '--export', '')
    else:
        d.update(utilisateur=os.environ.get('KBAK_DEST_USER', ''), port=int(opt(args, '--port', '22')))
    return d


def empreinte_tls(ip, port=443):
    try:
        with socket.create_connection((ip, port), timeout=5) as s, CTX.wrap_socket(s) as t:
            der = t.getpeercert(binary_form=True)
        return hashlib.sha256(der).hexdigest().upper()
    except OSError as e:
        return f'erreur {e}'


def empreinte_ssh(ip, port=22):
    r = subprocess.run(['ssh-keyscan', '-T', '5', '-p', str(port), ip], capture_output=True, text=True, timeout=30)
    out = []
    for ligne in sorted(r.stdout.splitlines()):
        p = ligne.split()
        if len(p) == 3 and not ligne.startswith('#'):
            out.append(f'{p[1]} SHA256:' + base64.b64encode(hashlib.sha256(base64.b64decode(p[2])).digest())
                       .decode().rstrip('='))
    return out


def etat(c) -> dict:
    e = c.get('/api/etat')
    cfg = c.get('/api/v1/config/export').decode()
    cfg = '\n'.join(ligne for ligne in cfg.splitlines() if not ligne.lstrip().startswith(('created:', 'generator:')))
    hote = urllib.parse.urlparse(c.url).hostname
    bmcs = {}
    for b in e['bmcs']:
        ip = b['ip'].split('/')[0]
        bmcs[b['id']] = {k: b[k] for k in ('solution', 'modele', 'licence', 'ip', 'nom', 'vm', 'hyperviseur',
                                           'service_tag', 'firmware', 'ecoutes')}
        bmcs[b['id']]['tls_sha256'] = empreinte_tls(ip, b['ecoutes'].get('https') or 443)
        bmcs[b['id']]['ssh'] = empreinte_ssh(ip, b['ecoutes'].get('ssh') or 22)
    jetons = [{k: j[k] for k in ('id', 'nom', 'role', 'cree', 'cree_par', 'expire')} for j in c.get('/api/v1/access/tokens')]
    locaux = c.get('/api/v1/access/local')
    locaux = [{k: v for k, v in u.items() if k not in ('derniere',)} for u in (locaux if isinstance(locaux, list)
                                                                               else locaux.get('comptes', []))]
    sv = c.get('/api/v1/appbackup/settings')
    return {'nom': e['nom'], 'version': e['version'], 'admin_tls_sha256': empreinte_tls(hote),
            'hyperviseurs': e['hyperviseurs'], 'bmcs': bmcs, 'config_sans_secrets': cfg,
            'comptes_locaux': locaux, 'jetons': jetons, 'acces': c.get('/api/v1/access'),
            'alertes': c.get('/api/v1/alerts')['config'], 'syslog': c.get('/api/v1/logs/syslog')['config'],
            'reglages': c.get('/api/v1/settings'), 'sauvegarde': sv, 'medias': c.get('/api/medias'),
            'audit': c.get('/api/v1/audit/verify')}


def comparer(a, b, chemin=''):
    diff = []
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            diff += comparer(a.get(k, '<absent>'), b.get(k, '<absent>'), f'{chemin}.{k}')
    elif a != b:
        diff.append((chemin, a, b))
    return diff


def principal(argv):
    url, cmd, *args = argv
    if cmd == 'comparer':
        a, b = (json.load(open(f)) for f in args[:2])
        diff = [d for d in comparer(a, b) if not d[0].startswith(('.audit.entrees', '.medias'))]
        for p, x, y in diff:
            print(f'{p} :\n  avant  {json.dumps(x, ensure_ascii=False)[:300]}\n  après  {json.dumps(y, ensure_ascii=False)[:300]}')
        print(f'audit : {a["audit"]} → {b["audit"]}')
        print('IDENTIQUES' if not diff else f'{len(diff)} différence(s)')
        return 1 if diff else 0
    c = Client(url)
    if cmd == 'restaurer-assistant':
        type_, hote, chemin, nom = args[:4]
        c.connecter(os.environ.get('KBMC_OVF_PASSWORD'))
        me = c.get('/api/v1/me')
        print('assistant affiché :', me.get('assistant'))
        dest = destination(args, type_, hote, chemin)
        corps = {'destination': dest, 'password': os.environ.get('KBAK_DEST_PASSWORD', '')}
        l = c.req('POST', '/api/v1/setup/restore/remote', corps)[1]
        print('destination', l['destination'], ':', [f['nom'] for f in l['files']])
        d = {**corps, 'source': 'remote', 'name': nom, 'passphrase': os.environ['KBAK_PHRASE']}
        ap = c.req('POST', '/api/v1/setup/restore', {**d, 'preview': True})[1]
        print('aperçu :', ap['entete']['host'], ap['entete']['version'], ap['entete']['created'],
              len(ap['elements']), 'éléments')
        r = c.req('POST', '/api/v1/setup/restore', d)[1]
        print('restauration :', json.dumps(r, ensure_ascii=False))
        c2 = Client(url)
        c2.connecter()
        print('connexion avec le compte restauré : ok, assistant =', c2.get('/api/v1/me').get('assistant'))
        return 0
    c.connecter()
    if cmd == 'peupler':
        c.req('POST', '/api/v1/access/local', {'utilisateur': 'ops-lecture', 'role': 'reader',
                                                'mot_de_passe': os.environ['KBMC_ADMIN_PASSWORD']}, ok=(200, 400, 409))
        j = c.req('POST', '/api/v1/access/tokens', {'name': 'essai-sauvegarde', 'role': 'operator', 'days': 30})[1]
        print('jeton', j['id'], 'créé (valeur non affichée)')
        c.req('PUT', '/api/v1/settings', {'request_log_days': 21})
        print('réglages : journal des requêtes 21 jours')
    elif cmd == 'regler':
        type_, hote, chemin = args[:3]
        d = {'actif': '--inactif' not in args, 'frequence': opt(args, '--frequence', 'quotidienne'),
             'jour': int(opt(args, '--jour', '0')), 'heure': opt(args, '--heure', '02:00'),
             'retention': int(opt(args, '--retention', '14')), 'destination': destination(args, type_, hote, chemin)}
        if os.environ.get('KBAK_DEST_PASSWORD'):
            d['password'] = os.environ['KBAK_DEST_PASSWORD']
        if os.environ.get('KBAK_PHRASE'):
            d['passphrase'] = os.environ['KBAK_PHRASE']
        r = c.req('PUT', '/api/v1/appbackup/settings', d)[1]
        print('réglages :', json.dumps(r, ensure_ascii=False))
        print('test :', json.dumps(c.req('POST', '/api/v1/appbackup/test', {})[1], ensure_ascii=False))
    elif cmd == 'lancer':
        print(json.dumps(c.req('POST', '/api/v1/appbackup/run', {})[1], ensure_ascii=False))
    elif cmd == 'statut':
        b = c.get('/api/v1/appbackup')
        print(json.dumps(b['status'], ensure_ascii=False, indent=1))
        print('locales :', [(x['nom'], x['taille']) for x in b['local']])
        s, r = c.req('GET', '/api/v1/appbackup/remote', ok=(200, 400, 502))
        print('destination :', json.dumps(r, ensure_ascii=False))
        print('audit appbackup :', [(a['action'], a['resultat'], a['cible']) for a in
                                    c.get('/api/v1/audit?limite=40') if a['action'].startswith('appbackup')][:12])
    elif cmd == 'etat':
        e = etat(c)
        json.dump(e, open(args[0], 'w'), ensure_ascii=False, indent=1, sort_keys=True)
        print(args[0], ':', len(e['bmcs']), 'BMC', {k: (v['ip'], v['tls_sha256'][:16], v['ssh'][:1]) for k, v in e['bmcs'].items()})
    else:
        sys.exit(__doc__)
    return 0


if __name__ == '__main__':
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    sys.exit(principal(sys.argv[1:]))
