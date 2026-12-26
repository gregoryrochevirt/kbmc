"""Interface d'administration HTTPS de l'appliance kbmc (API JSON + page unique).

Règle commune d'administration des applis locales : accès par comptes locaux (secours, toujours actifs), Keycloak
(OIDC) et Active Directory (LDAPS), jetons d'API ; rôles reader (Lecture) < operator (Opérateur) < admin
(Administrateur) ; second facteur TOTP ; pages Accès & sécurité, Système, Mises à jour, Configuration (révisions),
Alertes, Journaux (syslog distant, paquet de support), Journal d'audit (empreintes chaînées), Ports, À propos ; API
/api/v1/… (anciens chemins français servis en alias). Propre à kbmc : hyperviseurs, assistant « solution BMC → VM de
l'inventaire → IP dédiée + certificat », cache de médias, journal des requêtes (dont les non implémentées), schémas
vivants. Les interfaces iDRAC / iLO / XCC simulées ne passent pas par ce module.
"""
from __future__ import annotations

import asyncio
import ipaddress
import logging
import os
import secrets
import socket
import subprocess
import time
import types

from pydantic import ValidationError
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response

from . import VERSION, acces, annuaire, configfile as cf, crypto, personas, ports, schemas, store
from .messages import langue_requete, traduire
from .engine import ErreurBmc, nouvelle_bmc_defaut
from .vsphere import ErreurHyperviseur, Perimetre, Vsphere, empreinte_tls

log = logging.getLogger('kbmc.admin')
STATIQUE = os.path.join(os.path.dirname(__file__), 'static', 'admin')
# Dossier d'installation : /opt/kbmc dans l'appliance (paquet, LICENSE, VERSION de l'OVA), racine du dépôt en
# développement. Le code source servi (AGPL-3.0 § 13) est pris dans ce dossier, liste fermée de fichiers.
RACINE_INSTALLEE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCE_INCLUS = ('kbmc', 'LICENSE', 'README.md', 'CHANGELOG.md', 'appliance', 'docs', 'tools', 'tests')
AUTEURS = {'fr': 'Gregory Roche et Claude Code', 'en': 'Gregory Roche and Claude Code'}


def a_propos() -> dict:
    """Nom, versions (logiciel et OVA), auteurs, licence et adresse du code source de l'appliance."""
    ova = None
    f = os.path.join(RACINE_INSTALLEE, 'VERSION')
    if os.path.exists(f):
        ova = {'version': open(f).read().strip(), 'date': None}
        fb = os.path.join(RACINE_INSTALLEE, 'BUILD')
        if os.path.exists(fb):
            ova['date'] = open(fb).read().strip()
    return {'nom': 'kbmc', 'version': VERSION, 'ova': ova, 'auteurs': AUTEURS, 'licence': 'AGPL-3.0-or-later',
            'licence_url': '/licence', 'source_url': f'/source/kbmc-{VERSION}.tar.gz'}


def archive_source() -> bytes:
    """Archive tar.gz du code source installé (fichiers de SOURCE_INCLUS, sans caches Python)."""
    import io
    import tarfile
    tampon = io.BytesIO()

    def filtre(ti: tarfile.TarInfo):
        if '__pycache__' in ti.name.split('/') or ti.name.endswith('.pyc'):
            return None
        ti.uid = ti.gid = 0
        ti.uname = ti.gname = 'root'
        return ti
    with tarfile.open(fileobj=tampon, mode='w:gz') as t:
        for n in SOURCE_INCLUS:
            p = os.path.join(RACINE_INSTALLEE, n)
            if os.path.exists(p):
                t.add(p, arcname=f'kbmc-{VERSION}/{n}', filter=filtre)
    return tampon.getvalue()


COMMUN = os.path.join(os.path.dirname(__file__), 'static', 'commun')       # thème et langue, communs aux interfaces
DUREE_SESSION = 8 * 3600
CSP = ("default-src 'self'; img-src 'self' data: blob:; style-src 'self'; script-src 'self'; connect-src 'self'; "
       "frame-ancestors 'none'; base-uri 'none'; form-action 'self'")


class Refus(Exception):
    def __init__(self, statut: int, message: str, cle: str | None = None):
        super().__init__(message)
        self.statut, self.message, self.cle = statut, message, cle


NIVEAU = {r: i for i, r in enumerate(cf.ROLES_ADMIN)}
# clés des messages communs (réponse {"detail", "key"} ; l'interface traduit par la clé)
CLES = {acces.REFUS: 'auth.refused', acces.TOTP_REQUIS: 'totp.required', acces.TOTP_FAUX: 'totp.wrong',
        acces.TROP_ESSAIS: 'auth.too_many', acces.SESSION: 'auth.session', acces.CODE_FAUX: 'enroll.code_wrong',
        acces.DEJA_FAIT: 'enroll.done', acces.EXPIRE: 'enroll.expired', acces.MSG_IDENTIFIANT: 'account.username',
        acces.MDP_DIFFERENTS: 'password.mismatch', acces.MDP_ACTUEL: 'password.current'}
REAUTH = 'Confirmer avec le mot de passe ou le code TOTP.'


def erreur(message: str, langue: str, cle: str | None = None) -> dict:
    t = traduire(message, langue)
    return {'detail': message, 'key': cle or CLES.get(message, 'error'), 'erreur': t}


def creer(app_kbmc, etat_service) -> FastAPI:
    """app_kbmc : engine.Appliance ; etat_service : objet du serveur (écoutes actives, IP d'administration)."""
    api = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    A = app_kbmc

    @api.exception_handler(Refus)
    async def _refus(request: Request, e: Refus):
        return JSONResponse(erreur(e.message, langue_requete(request), e.cle), status_code=e.statut)

    @api.exception_handler(cf.ConfigError)
    async def _cfgerr(request: Request, e: cf.ConfigError):
        return JSONResponse(erreur(str(e), langue_requete(request)), status_code=400)

    @api.exception_handler(ValidationError)
    async def _validation(request: Request, e: ValidationError):
        # valeurs d'un objet de la configuration refusées par le modèle (champ absent ou mal formé) : 400, pas 500
        return JSONResponse(erreur(cf.errors_text(e), langue_requete(request)), status_code=400)

    @api.exception_handler(ErreurHyperviseur)
    async def _hyperr(request: Request, e: ErreurHyperviseur):
        return JSONResponse(erreur(str(e), langue_requete(request)), status_code=502)

    @api.exception_handler(ErreurBmc)
    async def _bmcerr(request: Request, e: ErreurBmc):
        return JSONResponse(erreur(e.message_source, langue_requete(request)), status_code=e.statut)

    @api.middleware('http')
    async def entetes(request: Request, suite):
        rep = await suite(request)
        rep.headers['X-Frame-Options'] = 'DENY'
        rep.headers['X-Content-Type-Options'] = 'nosniff'
        rep.headers['Referrer-Policy'] = 'no-referrer'
        rep.headers['Strict-Transport-Security'] = 'max-age=63072000'
        return rep

    # ---------------------------------------------------------------- sessions
    def session(request: Request, role: str = 'reader') -> dict:
        """Session (cookie + jeton anti-CSRF) ou jeton d'API (« Authorization: Bearer kbmc_… ») ; rôle minimum."""
        auth = request.headers.get('authorization', '')
        if auth.lower().startswith('bearer '):
            s = jeton_api(auth[7:].strip())
        else:
            j = request.cookies.get('kbmc_admin', '')
            r = store.q('SELECT * FROM sessions WHERE jeton=?', (j,)) if j else []
            if not r or time.time() - r[0]['vu'] > DUREE_SESSION:
                raise Refus(401, acces.SESSION)
            s = r[0]
            if request.method not in ('GET', 'HEAD') and request.headers.get('x-kbmc') != s['csrf']:
                raise Refus(403, 'jeton anti-CSRF absent ou faux')
            store.x('UPDATE sessions SET vu=? WHERE jeton=?', (time.time(), j))
        store.CONTEXTE.set({'methode': s.get('methode') or 'local', 'adresse': client(request)})
        if NIVEAU.get(s['role'], -1) < NIVEAU[role]:
            raise Refus(403, {'admin': 'réservé aux administrateurs',
                              'operator': 'réservé aux opérateurs et administrateurs'}.get(role, acces.SESSION))
        return s

    def jeton_api(valeur: str) -> dict:
        r = store.q('SELECT * FROM jetons WHERE empreinte=?', (crypto.empreinte_jeton(valeur),)) if valeur else []
        if not r or (r[0]['expire'] and r[0]['expire'] < time.time()):
            raise Refus(401, acces.SESSION)
        store.x('UPDATE jetons SET dernier=? WHERE id=?', (time.time(), r[0]['id']))
        return {'utilisateur': f'jeton:{r[0]["nom"]}', 'role': r[0]['role'], 'methode': 'token', 'csrf': '',
                'jeton': None, 'cree': r[0]['cree']}

    def reauth(s: dict, d: dict):
        """Actions destructives (alimentation, mise à jour) : mot de passe ou code TOTP redemandé ; session
        Keycloak ou jeton d'API : ouverte depuis moins de 5 minutes."""
        c = compte(s['utilisateur']) if s.get('methode', 'local') == 'local' else None
        mdp, code = str(d.get('mot_de_passe', '') or d.get('password', '')), str(d.get('code', '') or '')
        if c is not None:
            if (mdp and crypto.check_password(mdp, c['hash'])) or (code and c['totp'] and
                                                                   crypto.totp_check(c['totp'], code)):
                return
        elif s.get('methode') == 'ad' and mdp:
            try:
                annuaire.ad_authentifier(A.config.access.ad, A.secrets.ad_bind_password, s['utilisateur'], mdp)
                return
            except annuaire.ErreurAcces:
                pass
        elif s.get('methode') == 'oidc' and time.time() - s['cree'] < 300:
            return
        raise Refus(401, REAUTH, 'auth.reauth')

    FILTRES_AUDIT = {'ok': "resultat='ok'", 'echec': "resultat!='ok'",
                     'changements': "action NOT IN ('auth.login', 'auth.logout', 'auth.refus')",
                     'connexions': "action IN ('auth.login', 'auth.logout', 'auth.refus')"}
    oidc = annuaire.Oidc()

    def base_publique(request: Request) -> str:
        u = A.config.access.oidc.public_url
        if u:
            return u.rstrip('/')
        return f'https://{request.headers.get("host") or A.config.system.hostname}'

    def compte(nom: str):
        c = A.config
        if nom == c.admin.username:
            return {'nom': nom, 'role': 'admin', 'hash': c.admin.password_hash, 'totp': A.secrets.admin_totp}
        u = next((x for x in c.users if x.username == nom), None)
        if u:
            return {'nom': nom, 'role': u.role, 'hash': u.password_hash, 'totp': A.secrets.users_totp.get(nom)}
        return None

    limiteur = acces.Limiteur()

    def client(request: Request) -> str:
        return request.client.host if request.client else ''

    def limite(request: Request):
        if limiteur.bloque(client(request)):
            raise Refus(429, acces.TROP_ESSAIS)

    async def echec(request: Request, message: str, statut: int = 401, utilisateur: str = ''):
        limiteur.echec(client(request))
        store.audit(utilisateur[:40], 'auth.refus', '', {'motif': message}, resultat='echec',
                    adresse=client(request), methode='local')
        await asyncio.sleep(1)
        raise Refus(statut, message)

    def proposition_totp(utilisateur: str) -> dict:
        """Secret TOTP proposé (QR code SVG du serveur, secret en texte, URI otpauth)."""
        sec = crypto.totp_secret()
        uri = crypto.totp_uri(sec, utilisateur, A.config.system.hostname)
        return {'secret': sec, 'uri': uri, 'qr_svg': crypto.qr_svg(uri)}

    def ouvrir_session(c: dict, request: Request, methode: str = 'local', reponse=None, extra=None) -> JSONResponse:
        j, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(24)
        store.x('DELETE FROM sessions WHERE vu < ?', (time.time() - DUREE_SESSION,))
        store.x('INSERT INTO sessions(jeton, utilisateur, cree, vu, role, csrf, methode) VALUES(?,?,?,?,?,?,?)',
                (j, c['nom'], time.time(), time.time(), c['role'], csrf, methode))
        if methode == 'local':
            store.kv_set(f'derniere:{c["nom"]}', time.time())
        store.audit(c['nom'], 'auth.login', '', {'role': c['role']}, methode=methode, adresse=client(request))
        limiteur.reussite(client(request))
        r = reponse or JSONResponse({'ok': True, 'csrf': csrf, 'role': c['role'], 'totp': bool(c.get('totp')),
                                     **(extra or {})})
        r.set_cookie('kbmc_admin', j, httponly=True, secure=True, samesite='strict', max_age=DUREE_SESSION)
        return r

    def attente(prefixe: str, jeton: str) -> dict:
        """Étape en cours (enrôlement, enregistrement du TOTP à la connexion) : 15 minutes."""
        att = store.kv_get(f'{prefixe}:{jeton}') if jeton else None
        if not att or time.time() - att['ts'] > 900:
            raise Refus(400, acces.EXPIRE)
        return att

    async def corps(request: Request) -> dict:
        try:
            d = await request.json()
        except ValueError:
            raise Refus(400, 'JSON invalide') from None
        if not isinstance(d, dict):
            raise Refus(400, 'objet JSON attendu')
        return d

    def enregistrer(cfg, sec, s, action, detail=None):
        A.enregistrer(cfg, sec, s['utilisateur'], action, detail)

    # ---------------------------------------------------------------- page et fichiers
    @api.get('/')
    async def page():
        return FileResponse(os.path.join(STATIQUE, 'index.html'),
                            headers={'Cache-Control': 'no-cache', 'Content-Security-Policy': CSP})

    @api.get('/static/{f:path}')
    async def statique(f: str):
        base, rel = (COMMUN, f[7:]) if f.startswith('commun/') else (STATIQUE, f)
        p = os.path.realpath(os.path.join(base, rel))
        if not p.startswith(os.path.realpath(base) + os.sep) or not os.path.isfile(p):
            return PlainTextResponse('introuvable', status_code=404)
        return FileResponse(p, headers={'Cache-Control': 'no-cache'})

    @api.get('/favicon.ico')
    async def favicon():
        return FileResponse(os.path.join(STATIQUE, 'favicon.svg'), media_type='image/svg+xml')

    # ---------------------------------------------------------------- connexion, installation
    # ---------------------------------------------------------------- À propos, licence, code source (AGPL § 13)
    @api.get('/api/v1/about')
    @api.get('/api/apropos')
    async def apropos():
        return a_propos()

    @api.get('/licence')
    async def licence():
        f = os.path.join(RACINE_INSTALLEE, 'LICENSE')
        return FileResponse(f, media_type='text/plain; charset=utf-8', headers={'Cache-Control': 'no-cache'})

    @api.get('/source/kbmc-{v}.tar.gz')
    async def source(v: str):
        if v != VERSION:
            raise Refus(404, 'version inconnue')
        donnees = await asyncio.to_thread(archive_source)
        return Response(donnees, media_type='application/gzip',
                        headers={'Content-Disposition': f'attachment; filename="kbmc-{VERSION}.tar.gz"'})

    @api.get('/api/v1/auth/methods')
    @api.get('/api/public')
    async def public():
        c = A.config
        return {'version': VERSION, 'nom': c.system.hostname, 'langue': c.system.language,
                'installation': c.admin.password_hash is None, 'utilisateur': c.admin.username,
                'methodes': {'local': True, 'oidc': c.access.oidc.enabled and bool(c.access.oidc.issuer),
                             'ad': c.access.ad.enabled}}

    # Premier accès sans mot de passe dans l'OVF (règle commune des appliances) : code d'enrôlement affiché sur la
    # console → identifiant + mot de passe + double authentification facultative (cochée d'office, QR code).
    @api.post('/api/installation/debut')
    async def installation_debut(request: Request):
        if A.config.admin.password_hash is not None:
            raise Refus(409, acces.DEJA_FAIT)
        limite(request)
        d = await corps(request)
        if not acces.code_correct(d.get('code', ''), acces.code_enrolement(A.dossier)):
            limiteur.echec(client(request))
            await asyncio.sleep(2)
            raise Refus(403, acces.CODE_FAUX)
        jeton = secrets.token_urlsafe(24)
        prop = proposition_totp(A.config.admin.username)
        store.x("DELETE FROM kv WHERE cle LIKE 'enrolement:%'")          # une seule étape en cours
        store.kv_set(f'enrolement:{jeton}', {'ts': time.time(), 'secret': prop['secret']})
        return {'jeton': jeton, 'utilisateur': A.config.admin.username, **prop}

    @api.post('/api/installation')
    async def installation(request: Request):
        if A.config.admin.password_hash is not None:
            raise Refus(409, acces.DEJA_FAIT)
        d = await corps(request)
        att = attente('enrolement', str(d.get('jeton', '')))
        nom = str(d.get('utilisateur', '')).strip()
        if not acces.identifiant_valide(nom) or any(u.username == nom for u in A.config.users):
            raise Refus(400, acces.MSG_IDENTIFIANT)
        mdp = str(d.get('mot_de_passe', ''))
        p = crypto.password_policy(mdp)
        if p:
            raise Refus(400, p)
        if 'confirmation' in d and str(d['confirmation']) != mdp:
            raise Refus(400, acces.MDP_DIFFERENTS)
        avec_totp = bool(d.get('totp_active'))
        if avec_totp and not crypto.totp_check(att['secret'], str(d.get('code_totp', ''))):
            raise Refus(400, acces.TOTP_FAUX)
        cfg, sec = A.copie()
        cfg.admin.username = nom
        cfg.admin.password_hash = crypto.hash_password(mdp)
        sec.admin_totp = att['secret'] if avec_totp else None
        store.CONTEXTE.set({'methode': 'enrolement', 'adresse': client(request)})
        A.enregistrer(cfg, sec, 'enrolement', 'account.enrol', {'compte': nom, 'totp': avec_totp})
        store.x("DELETE FROM kv WHERE cle LIKE 'enrolement:%' OR cle IN ('totp-enrolement', 'mdp-ovf')")
        acces.effacer_code(A.dossier)
        acces.demander_mdp_console(A.dossier, mdp)
        store.kv_set(acces.ASSISTANT, True)        # étapes Machine, Accès centralisé, Terminé de l'assistant
        # session ouverte tout de suite : l'assistant continue (Machine, Accès centralisé, Terminé)
        return ouvrir_session(compte(nom), request, extra={'utilisateur': nom})

    @api.post('/api/v1/auth/login')
    @api.post('/api/connexion')
    async def connexion(request: Request):
        limite(request)
        d = await corps(request)
        nom = str(d.get('utilisateur', '') or d.get('username', ''))[:200]
        mdp = str(d.get('mot_de_passe', '') or d.get('password', ''))
        if 'totp' not in d and d.get('code'):
            d['totp'] = d['code']
        c = compte(nom)
        ad = A.config.access.ad
        if (c is None or d.get('methode') == 'ad') and ad.enabled:
            # compte inconnu localement : Active Directory (LDAPS), rôle déduit des groupes
            try:
                qui, groupes = await asyncio.to_thread(annuaire.ad_authentifier, ad, A.secrets.ad_bind_password,
                                                       nom, mdp)
            except annuaire.ErreurAcces as e:
                if e.statut == 401:
                    await echec(request, acces.REFUS, utilisateur=nom)
                raise Refus(e.statut, e.message) from None
            role = annuaire.role_des_groupes(groupes, ad)
            if not role:
                await echec(request, acces.REFUS, 403, nom)
            return ouvrir_session({'nom': qui, 'role': role, 'totp': None}, request, 'ad')
        if c is None or not crypto.check_password(mdp, c['hash']):
            await echec(request, acces.REFUS, utilisateur=nom)
        if c['totp']:
            if not d.get('totp'):
                return JSONResponse({'totp_requis': True, 'erreur': traduire(acces.TOTP_REQUIS, langue_requete(request))},
                                    status_code=401)
            if not crypto.totp_check(c['totp'], str(d.get('totp', ''))):
                await echec(request, acces.TOTP_FAUX, utilisateur=nom)
        elif c['role'] == 'admin' and nom == A.config.admin.username and store.kv_get('totp-enrolement') == nom:
            # double authentification demandée au déploiement (kbmc.admin_totp) : enregistrée avant la session
            jeton = secrets.token_urlsafe(24)
            prop = proposition_totp(nom)
            store.x("DELETE FROM kv WHERE cle LIKE 'totp-connexion:%'")
            store.kv_set(f'totp-connexion:{jeton}', {'ts': time.time(), 'secret': prop['secret'], 'utilisateur': nom})
            return JSONResponse({'totp_enrolement': True, 'jeton': jeton, **prop}, status_code=401)
        return ouvrir_session(c, request)

    @api.post('/api/v1/auth/totp')
    @api.post('/api/connexion/totp')
    async def connexion_totp(request: Request):
        """Fin de la première connexion avec double authentification demandée au déploiement."""
        limite(request)
        d = await corps(request)
        att = attente('totp-connexion', str(d.get('jeton', '')))
        if not crypto.totp_check(att['secret'], str(d.get('code', ''))):
            await echec(request, acces.TOTP_FAUX, 400, att['utilisateur'])
        cfg, sec = A.copie()
        if cfg.admin.username != att['utilisateur']:
            raise Refus(400, acces.EXPIRE)
        sec.admin_totp = att['secret']
        store.CONTEXTE.set({'methode': 'local', 'adresse': client(request)})
        A.enregistrer(cfg, sec, att['utilisateur'], 'account.totp_enable')
        store.x("DELETE FROM kv WHERE cle LIKE 'totp-connexion:%' OR cle='totp-enrolement'")
        return ouvrir_session(compte(att['utilisateur']), request)

    @api.post('/api/v1/auth/logout')
    @api.post('/api/deconnexion')
    async def deconnexion(request: Request):
        s = session(request)
        store.x('DELETE FROM sessions WHERE jeton=?', (s['jeton'],))
        store.audit(s['utilisateur'], 'auth.logout')
        fin = None
        if s.get('methode') == 'oidc':
            fin = oidc.fin_session(A.config.access.oidc, base_publique(request))
        r = JSONResponse({'ok': True, 'redirection': fin})
        r.delete_cookie('kbmc_admin')
        return r

    @api.get('/api/v1/me')
    @api.get('/api/moi')
    async def moi(request: Request):
        s = session(request)
        methode = s.get('methode') or 'local'
        c = (compte(s['utilisateur']) or {}) if methode == 'local' else {}
        principal = methode == 'local' and s['utilisateur'] == A.config.admin.username
        return {'utilisateur': s['utilisateur'], 'role': s['role'], 'csrf': s['csrf'], 'totp': bool(c.get('totp')),
                'methode': methode, 'local': methode == 'local',
                'mdp_ovf': principal and bool(store.kv_get('mdp-ovf')),
                'assistant': principal and s['role'] == 'admin' and bool(store.kv_get(acces.ASSISTANT))}

    @api.post('/api/v1/me/password')
    @api.post('/api/moi/mot-de-passe')
    async def changer_mdp(request: Request):
        s = session(request)
        d = await corps(request)
        c = compte(s['utilisateur'])
        if not crypto.check_password(str(d.get('actuel', '')), c['hash']):
            raise Refus(403, acces.MDP_ACTUEL)
        p = crypto.password_policy(str(d.get('nouveau', '')))
        if p:
            raise Refus(400, p)
        cfg, sec = A.copie()
        h = crypto.hash_password(d['nouveau'])
        principal = s['utilisateur'] == cfg.admin.username
        if principal:
            cfg.admin.password_hash = h
        else:
            next(x for x in cfg.users if x.username == s['utilisateur']).password_hash = h
        enregistrer(cfg, sec, s, 'account.password')
        if principal:
            store.kv_set('mdp-ovf', None)
            acces.demander_mdp_console(A.dossier, d['nouveau'])      # compte console : même mot de passe
        return {'ok': True}

    @api.post('/api/v1/me/totp/start')
    @api.post('/api/moi/totp/debut')
    async def totp_debut(request: Request):
        s = session(request)
        prop = proposition_totp(s['utilisateur'])
        store.kv_set(f'totp-attente:{s["utilisateur"]}', {'secret': prop['secret'], 'ts': time.time()})
        return prop

    @api.post('/api/v1/me/totp/enable')
    @api.post('/api/moi/totp/confirmer')
    async def totp_confirmer(request: Request):
        s = session(request)
        d = await corps(request)
        att = store.kv_get(f'totp-attente:{s["utilisateur"]}')
        if not att or time.time() - att['ts'] > 900:
            raise Refus(400, acces.EXPIRE)
        if not crypto.totp_check(att['secret'], str(d.get('code', ''))):
            raise Refus(400, acces.TOTP_FAUX)
        cfg, sec = A.copie()
        if s['utilisateur'] == cfg.admin.username:
            sec.admin_totp = att['secret']
        else:
            sec.users_totp[s['utilisateur']] = att['secret']
        enregistrer(cfg, sec, s, 'account.totp_enable')
        store.kv_set(f'totp-attente:{s["utilisateur"]}', None)
        if s['utilisateur'] == cfg.admin.username:
            store.kv_set('totp-enrolement', None)
        return {'ok': True}

    @api.post('/api/v1/me/totp/disable')
    @api.post('/api/moi/totp/retirer')
    async def totp_retirer(request: Request):
        s = session(request)
        d = await corps(request)
        c = compte(s['utilisateur'])
        if not c['totp'] or not crypto.totp_check(c['totp'], str(d.get('code', ''))):
            raise Refus(400, acces.TOTP_FAUX)
        cfg, sec = A.copie()
        if s['utilisateur'] == cfg.admin.username:
            sec.admin_totp = None
        else:
            sec.users_totp.pop(s['utilisateur'], None)
        enregistrer(cfg, sec, s, 'account.totp_disable')
        return {'ok': True}

    # ---------------------------------------------------------------- comptes locaux
    @api.get('/api/v1/access/local')
    @api.get('/api/comptes')
    async def comptes(request: Request):
        session(request, 'admin')
        c = A.config
        return [{'utilisateur': c.admin.username, 'role': 'admin', 'principal': True, 'totp': bool(A.secrets.admin_totp),
                 'derniere': store.kv_get(f'derniere:{c.admin.username}')}] + \
            [{'utilisateur': u.username, 'role': u.role, 'principal': False,
              'totp': u.username in A.secrets.users_totp, 'derniere': store.kv_get(f'derniere:{u.username}')}
             for u in c.users]

    @api.post('/api/v1/access/local')
    @api.post('/api/comptes')
    async def compte_creer(request: Request):
        s = session(request, 'admin')
        d = await corps(request)
        p = crypto.password_policy(str(d.get('mot_de_passe', '')))
        if p:
            raise Refus(400, p)
        nom = str(d.get('utilisateur', ''))
        if not acces.identifiant_valide(nom) or nom == A.config.admin.username or \
                any(u.username == nom for u in A.config.users):
            raise Refus(400, acces.MSG_IDENTIFIANT)
        cfg, sec = A.copie()
        cfg.users.append(cf.LocalUser(username=nom, role=d.get('role', 'reader'),
                                      password_hash=crypto.hash_password(d['mot_de_passe'])))
        enregistrer(cfg, sec, s, 'account.create', {'compte': nom, 'role': d.get('role', 'reader')})
        return {'ok': True}

    @api.post('/api/v1/access/local/{nom}/totp/reset')
    async def compte_totp_reset(nom: str, request: Request):
        s = session(request, 'admin')
        cfg, sec = A.copie()
        if nom == cfg.admin.username:
            sec.admin_totp = None
        elif any(u.username == nom for u in cfg.users):
            sec.users_totp.pop(nom, None)
        else:
            raise Refus(404, 'compte inconnu (le compte principal ne se supprime pas)')
        enregistrer(cfg, sec, s, 'account.totp_reset', {'compte': nom})
        return {'ok': True}

    @api.delete('/api/v1/access/local/{nom}')
    @api.delete('/api/comptes/{nom}')
    async def compte_suppr(nom: str, request: Request):
        s = session(request, 'admin')
        cfg, sec = A.copie()
        if not any(u.username == nom for u in cfg.users):
            raise Refus(404, 'compte inconnu (le compte principal ne se supprime pas)')
        cfg.users = [u for u in cfg.users if u.username != nom]
        sec.users_totp.pop(nom, None)
        enregistrer(cfg, sec, s, 'account.delete', {'compte': nom})
        store.x('DELETE FROM sessions WHERE utilisateur=?', (nom,))
        return {'ok': True}

    # ---------------------------------------------------------------- état général
    def resume_bmc(b) -> dict:
        sim = A.bmcs.get(b.id)
        alim = None
        if sim is not None:
            t, v = sim._cache_alim
            alim = v or None
        e = etat_service.ecoutes.get(b.id, {})
        return {'id': b.id, 'solution': personas.get(b.solution).nom, 'id_solution': b.solution, 'modele': b.model,
                'licence': b.license, 'ip': b.network.address,
                'nom': b.network.hostname, 'vm': b.vm.name, 'hyperviseur': b.vm.hypervisor, 'alimentation': alim,
                'service_tag': b.service_tag, 'firmware': b.firmware, 'ecoutes': e,
                'media': (sim.etat['vmedia']['1'] if sim else {}).get('image'),
                'media_etat': (sim.etat['vmedia']['1'] if sim else {}).get('etat')}

    def resume_sauvegarde() -> dict | None:
        """Sauvegarde de l'application au tableau de bord : dernière tentative, dernière réussite, prochaine."""
        S = getattr(etat_service, 'sauvegardes', None)
        if S is None:
            return None
        r = S.resume()
        garder = ('ts', 'ok', 'fichier', 'taille', 'destination', 'planifiee', 'erreur', 'erreur_en')
        return {'actif': r['actif'], 'prochaine': r['prochaine'], 'destination': r['destination'],
                'derniere': {k: v for k, v in (r['derniere'] or {}).items() if k in garder} or None,
                'reussie': {k: v for k, v in (r['reussie'] or {}).items() if k in garder} or None}

    @api.get('/api/etat')
    async def etat(request: Request):
        session(request)
        c = A.config
        return {'version': VERSION, 'nom': c.system.hostname, 'ip_admin': etat_service.ip_admin,
                'hyperviseurs': [{'id': h.id, 'adresse': h.address, 'utilisateur': h.username,
                                  'datastore': h.media_datastore, 'perimetre': h.scope.model_dump()}
                                 for h in c.hypervisors],
                'bmcs': [resume_bmc(b) for b in c.bmcs], 'cache': A.cache.occupation(),
                'sauvegarde': resume_sauvegarde(),
                'erreurs': [dict(x, message=traduire(x['message'], langue_requete(request))) for x in etat_service.erreurs[-20:]]}

    @api.post('/api/bmcs/{bid}/rafraichir')
    async def rafraichir(bid: str, request: Request):
        session(request)
        sim = A.bmc(bid)
        sim._invalider()
        return {'alimentation': await asyncio.to_thread(sim.alimentation)}

    # ---------------------------------------------------------------- hyperviseurs
    @api.post('/api/hyperviseurs/empreinte')
    async def empreinte(request: Request):
        session(request, 'admin')
        d = await corps(request)
        try:
            e = await asyncio.to_thread(empreinte_tls, str(d.get('adresse', '')), int(d.get('port', 443)))
        except (OSError, ValueError) as x:
            raise Refus(502, f'injoignable : {x}') from None
        return {'empreinte': e}

    @api.post('/api/hyperviseurs')
    async def hyp_ajouter(request: Request):
        s = session(request, 'admin')
        d = await corps(request)
        cfg, sec = A.copie()
        h = cf.Hypervisor(id=d.get('id', ''), address=d.get('adresse', ''), port=int(d.get('port', 443)),
                          username=d.get('utilisateur', ''), thumbprint=d.get('empreinte', ''),
                          scope=cf.Scope(name_prefix=d.get('prefixe', ''), hosts=d.get('hotes') or [],
                                         datacenters=d.get('centres') or []),
                          media_datastore=d.get('datastore', ''))
        mdp = str(d.get('mot_de_passe', '')) or sec.hypervisor_passwords.get(h.id, '')
        v = Vsphere(h.address, h.username, mdp, h.thumbprint,
                    Perimetre(h.scope.name_prefix, list(h.scope.hosts), list(h.scope.datacenters)), h.port)
        try:
            ap = await asyncio.to_thread(v.apropos)
            manque = await asyncio.to_thread(v.privileges_manquants)
            ds = await asyncio.to_thread(v.datastores)
        finally:
            v.fermer()
        if h.media_datastore not in [x['nom'] for x in ds]:
            raise Refus(400, f'datastore {h.media_datastore} introuvable ou hors périmètre')
        cfg.hypervisors = [x for x in cfg.hypervisors if x.id != h.id] + [h]
        sec.hypervisor_passwords[h.id] = mdp
        enregistrer(cfg, sec, s, 'hyperviseur.enregistre', {'id': h.id, 'adresse': h.address})
        return {'ok': True, 'apropos': ap, 'privileges_manquants': manque}

    @api.get('/api/hyperviseurs/{hid}/inventaire')
    async def inventaire(hid: str, request: Request):
        session(request)
        h = A.hyperviseur(hid)
        vms = await asyncio.to_thread(h.arbre)
        liees = {b.vm.name: b.id for b in A.config.bmcs if b.vm.hypervisor == hid}
        for x in vms:
            x['bmc'] = liees.get(x['nom'])
        return {'vms': vms, 'datastores': await asyncio.to_thread(h.datastores)}

    @api.delete('/api/hyperviseurs/{hid}')
    async def hyp_suppr(hid: str, request: Request):
        s = session(request, 'admin')
        cfg, sec = A.copie()
        if any(b.vm.hypervisor == hid for b in cfg.bmcs):
            raise Refus(409, 'des BMC simulées utilisent cet hyperviseur')
        cfg.hypervisors = [x for x in cfg.hypervisors if x.id != hid]
        sec.hypervisor_passwords.pop(hid, None)
        enregistrer(cfg, sec, s, 'hyperviseur.supprime', {'id': hid})
        return {'ok': True}

    # ---------------------------------------------------------------- BMC simulées (assistant)
    @api.get('/api/bmcs/proposition')
    async def proposition(request: Request, solution: str = 'idrac9'):
        session(request)
        if solution not in personas.PERSONAS:
            raise Refus(400, f'solution inconnue : {solution}')
        P = personas.get(solution)
        d = nouvelle_bmc_defaut(A, solution)
        d['ip_proposee'] = ip_libre_proposee()
        d['modeles'] = list(P.modeles)
        d['licences'] = [{'id': k, 'nom': v, 'media': k in P.licences_media} for k, v in P.licences.items()]
        d['utilisateur'] = P.compte[0]
        d['suffixe'] = P.suffixe
        d['serie_long'] = P.serie_long
        d['user_max'] = P.user_max
        d['fw_motif'] = P.fw_motif
        d['solutions'] = [{'id': x.id, 'nom': x.nom, 'famille': x.famille, 'editeur': x.editeur}
                          for x in personas.PERSONAS.values()]
        d['mot_de_passe'] = crypto.random_password(12)
        return d

    def ip_libre_proposee() -> str | None:
        prises = {b.network.address.split('/')[0] for b in A.config.bmcs}
        base = etat_service.reseau_bmc()
        if not base:
            return None
        for ip in base.hosts():
            s = str(ip)
            if s in prises or s == etat_service.ip_admin or s.endswith('.254') or s.endswith('.1'):
                continue
            if int(s.split('.')[-1]) < 20:
                continue
            return f'{s}/{base.prefixlen}'
        return None

    @api.post('/api/bmcs/verifier-ip')
    async def verifier_ip(request: Request):
        session(request, 'operator')
        d = await corps(request)
        try:
            ip = str(ipaddress.ip_interface(str(d.get('adresse', ''))).ip)
        except ValueError:
            raise Refus(400, 'adresse IPv4 avec préfixe attendue (ex. 192.0.2.21/24)') from None
        if any(b.network.address.split('/')[0] == ip for b in A.config.bmcs if b.id != d.get('bmc')):
            return {'libre': False, 'raison': traduire('déjà attribuée à une autre BMC', langue_requete(request))}
        occupe = await asyncio.to_thread(adresse_repond, ip)
        return {'libre': not occupe,
                'raison': traduire('répond déjà sur le réseau (ping ou ARP)', langue_requete(request)) if occupe else ''}

    @api.post('/api/bmcs')
    async def bmc_creer(request: Request):
        s = session(request, 'operator')
        d = await corps(request)
        cfg, sec = A.copie()
        bid = str(d.get('id', ''))
        if any(b.id == bid for b in cfg.bmcs):
            raise Refus(409, f'BMC {bid} existe déjà')
        h = A.hyperviseur(str(d.get('hyperviseur', '')))
        vm = await asyncio.to_thread(h.vm, str(d.get('vm', '')))      # contrôle du périmètre
        mdp = str(d.get('mot_de_passe', ''))
        try:
            cf.verifier_mdp_bmc(mdp, 'mot de passe du compte root')
        except ValueError as e:
            raise Refus(400, str(e)) from None
        sol = str(d.get('solution') or 'idrac9')
        if sol not in personas.PERSONAS:
            raise Refus(400, f'solution inconnue : {sol}')
        defaut = nouvelle_bmc_defaut(A, sol)
        b = cf.Bmc(id=bid, solution=sol, model=d.get('modele') or defaut['model'],
                   license=d.get('licence') or defaut['license'], firmware=d.get('firmware') or defaut['firmware'],
                   service_tag=d.get('service_tag') or defaut['service_tag'],
                   bios_version=d.get('bios_version') or defaut['bios_version'],
                   vm=cf.BmcVm(hypervisor=d['hyperviseur'], name=d['vm'], moid=vm._moId),
                   network=cf.BmcNetwork(address=d.get('adresse', ''), gateway=d.get('passerelle') or None,
                                         hostname=d.get('nom', '')),
                   accounts=[cf.BmcAccount(slot=defaut['accounts'][0]['slot'],
                                           username=d.get('utilisateur') or defaut['accounts'][0]['username'],
                                           role='Administrator')],
                   sol_port=d.get('sol_port') or None)
        if d.get('certificat') and d.get('cle'):
            try:
                crypto.verifier_paire(d['certificat'], d['cle'])
            except (ValueError, TypeError) as e:
                raise Refus(400, f'certificat : {e}') from None
            b.certificate = cf.BmcCertificate(mode='imported', pem=d['certificat'])
            sec.bmc_keys[bid] = d['cle']
        cfg.bmcs.append(b)
        sec.bmc_passwords.setdefault(bid, {})[b.accounts[0].username] = mdp
        enregistrer(cfg, sec, s, 'bmc.creee', {'id': bid, 'vm': b.vm.name, 'ip': b.network.address})
        await asyncio.to_thread(A.certificat, bid)
        return {'ok': True, 'id': bid, 'avertissement': await port_serie(b, langue_requete(request))}

    async def port_serie(b, langue: str = 'fr') -> str | None:
        """SOL : port série réseau (mode serveur) ajouté à la VM ; possible seulement VM éteinte."""
        if not b.sol_port:
            return None
        try:
            await asyncio.to_thread(A.hyperviseur(b.vm.hypervisor).port_serie, b.vm.name, b.sol_port)
            return None
        except ErreurHyperviseur as e:
            return traduire(f'SOL : {e}', langue)

    @api.patch('/api/bmcs/{bid}')
    async def bmc_modifier(bid: str, request: Request):
        s = session(request, 'operator')
        d = await corps(request)
        cfg, sec = A.copie()
        b = next((x for x in cfg.bmcs if x.id == bid), None)
        if b is None:
            raise Refus(404, 'BMC inconnue')
        for cle, attr in (('modele', 'model'), ('licence', 'license'), ('firmware', 'firmware'),
                          ('bios_version', 'bios_version'), ('sol_port', 'sol_port')):
            if cle in d:
                setattr(b, attr, d[cle] if d[cle] != '' else None)
        if 'services' in d:
            b.services = cf.BmcServices(**{**b.services.model_dump(), **d['services']})
        if 'adresse' in d or 'nom' in d or 'passerelle' in d:
            b.network = cf.BmcNetwork(address=d.get('adresse', b.network.address),
                                      gateway=d.get('passerelle', b.network.gateway) or None,
                                      hostname=d.get('nom', b.network.hostname))
            b.certificate = cf.BmcCertificate() if b.certificate.mode == 'self-signed' else b.certificate
            if b.certificate.mode == 'self-signed':
                sec.bmc_keys.pop(bid, None)
        if d.get('mot_de_passe_root'):
            try:
                cf.verifier_mdp_bmc(d['mot_de_passe_root'])
            except ValueError as e:
                raise Refus(400, str(e)) from None
            sec.bmc_passwords.setdefault(bid, {})[b.accounts[0].username] = d['mot_de_passe_root']
        enregistrer(cfg, sec, s, 'bmc.modifiee', {'id': bid, 'champs': sorted(d)})
        await asyncio.to_thread(A.certificat, bid)
        return {'ok': True, 'avertissement': await port_serie(b, langue_requete(request)) if 'sol_port' in d else None}

    @api.delete('/api/bmcs/{bid}')
    async def bmc_suppr(bid: str, request: Request):
        s = session(request, 'operator')
        cfg, sec = A.copie()
        if not any(b.id == bid for b in cfg.bmcs):
            raise Refus(404, 'BMC inconnue')
        sim = A.bmcs.get(bid)
        if sim is not None and sim.media('1')['inserted']:
            try:
                await asyncio.to_thread(sim.ejecter, '1', 'admin')
            except ErreurBmc as e:
                log.warning('éjection avant suppression : %s', e.message)
        cfg.bmcs = [b for b in cfg.bmcs if b.id != bid]
        sec.bmc_passwords.pop(bid, None)
        sec.bmc_keys.pop(bid, None)
        enregistrer(cfg, sec, s, 'bmc.supprimee', {'id': bid})
        for t in ('etat', 'jobs', 'journal'):
            store.x(f'DELETE FROM {t} WHERE bmc=?', (bid,))      # noqa: S608 — nom de table constant
        return {'ok': True}

    # ---------------------------------------------------------------- cache de médias
    @api.get('/api/medias')
    async def medias(request: Request):
        session(request)
        return {'medias': A.cache.lister(), 'occupation': A.cache.occupation()}

    @api.delete('/api/medias/{sha}')
    async def media_suppr(sha: str, request: Request):
        s = session(request, 'operator')
        if any(sim.etat['vmedia'][k].get('sha256') == sha for sim in A.bmcs.values() for k in ('1', '2')):
            raise Refus(409, 'image connectée à une BMC : déconnectez-la d\'abord')
        A.cache.purger(sha)
        store.audit(s['utilisateur'], 'media.purge', sha)
        return {'ok': True}

    # ---------------------------------------------------------------- journaux
    @api.get('/api/requetes')
    async def requetes(request: Request, bmc: str = '', non_implementees: int = 0, limite: int = 300):
        session(request)
        sql, args = 'SELECT * FROM requetes WHERE 1=1', []
        if bmc:
            sql += ' AND bmc=?'
            args.append(bmc)
        if non_implementees:
            sql += ' AND implemente=0'
        sql += ' ORDER BY id DESC LIMIT ?'
        args.append(max(1, min(limite, 5000)))
        return store.q(sql, tuple(args))

    @api.get('/api/requetes/synthese')
    async def synthese(request: Request):
        session(request)
        return store.q('SELECT bmc, proto, methode, chemin, outil, COUNT(*) AS n, MAX(ts) AS dernier FROM requetes '
                       'WHERE implemente=0 GROUP BY bmc, proto, methode, chemin, outil ORDER BY n DESC LIMIT 500')

    @api.get('/api/v1/audit')
    @api.get('/api/audit')
    async def audit(request: Request, limite: int = 300, filtre: str = ''):
        session(request)
        sql, args = 'SELECT * FROM audit', []
        if filtre in FILTRES_AUDIT:
            sql += ' WHERE ' + FILTRES_AUDIT[filtre]
        sql += ' ORDER BY id DESC LIMIT ?'
        return store.q(sql, (*args, max(1, min(limite, 5000))))

    @api.get('/api/v1/audit/verify')
    async def audit_verifier(request: Request):
        session(request)
        return store.verifier_audit()

    # ---------------------------------------------------------------- fichier de configuration
    @api.post('/api/v1/config/export')
    @api.post('/api/config/export')
    async def config_export(request: Request):
        s = session(request, 'admin')
        d = await corps(request)
        cfg, sec = A.copie()
        cfg.meta = cf.Meta(created=time.strftime('%Y-%m-%dT%H:%M:%S%z'), source_host=cfg.system.hostname,
                           kbmc_version=VERSION, generator='kbmc admin')
        phrase = str(d.get('phrase', ''))
        if phrase:
            if len(phrase) < 12:
                raise Refus(400, 'phrase de passe : 12 caractères au moins')
            cfg.secrets = cf.encrypt_secrets(sec, phrase)
        store.audit(s['utilisateur'], 'config.export', 'avec secrets' if phrase else 'sans secrets')
        texte = cf.dump_yaml(cfg)
        return Response(texte, media_type='application/yaml',
                        headers={'Content-Disposition': f'attachment; filename="kbmc-config-{cfg.system.hostname}.yaml"'})

    def lire_proposition(d: dict) -> tuple[cf.KbmcConfig, cf.Secrets]:
        nouveau = cf.load(str(d.get('texte', '')))
        sec = A.secrets.model_copy(deep=True)
        if nouveau.secrets is not None:
            sec = cf.decrypt_secrets(nouveau.secrets, str(d.get('phrase', '')) or None)
        nouveau = nouveau.model_copy(update={'secrets': None, 'meta': None})
        manque = [b.id for b in nouveau.bmcs if not sec.bmc_passwords.get(b.id)]
        manque += [h.id for h in nouveau.hypervisors if not sec.hypervisor_passwords.get(h.id)]
        return nouveau, sec, manque

    @api.post('/api/v1/config/preview')
    @api.post('/api/config/apercu')
    async def config_apercu(request: Request):
        session(request, 'admin')
        d = await corps(request)
        nouveau, _, manque = lire_proposition(d)
        actuel = cf.to_dict(A.config)
        prop = cf.to_dict(nouveau)
        for x in (actuel, prop):
            x.pop('meta', None)
            x.pop('secrets', None)
        diff = cf.diff(actuel, prop)
        return {'differences': diff, 'sections': cf.sections_changees(diff), 'secrets_manquants': manque}

    @api.post('/api/v1/config/apply')
    @api.post('/api/config/appliquer')
    async def config_appliquer(request: Request):
        s = session(request, 'admin')
        d = await corps(request)
        nouveau, sec, manque = lire_proposition(d)
        if manque:
            raise Refus(400, 'secrets absents pour : ' + ', '.join(manque) + ' (exportez avec une phrase de passe, '
                        'ou déclarez ces éléments dans l\'interface)')
        if nouveau.admin.password_hash is None:
            nouveau.admin.password_hash = A.config.admin.password_hash
        diff = cf.diff(cf.to_dict(A.config), cf.to_dict(nouveau))
        enregistrer(nouveau, sec, s, 'config.appliquee', {'sections': cf.sections_changees(diff), 'n': len(diff)})
        return {'ok': True, 'sections': cf.sections_changees(diff)}

    @api.get('/api/v1/config/schema')
    @api.get('/api/config/schema')
    async def config_schema():
        return JSONResponse(cf.json_schema())

    # ---------------------------------------------------------------- schémas vivants
    def donnees_schema() -> dict:
        c = A.config
        h = c.hypervisors[0] if c.hypervisors else None
        bmcs = []
        for b in c.bmcs:
            r = resume_bmc(b)
            sim = A.bmcs.get(b.id)
            hote = ''
            if sim is not None and sim._cache_hw[1]:
                hote = sim._cache_hw[1].get('hote', '')
            bmcs.append({'id': b.id, 'ip': b.network.address.split('/')[0], 'modele': b.model,
                         'solution': personas.get(b.solution).nom,
                         'vm': b.vm.name, 'hote': hote or (h.scope.hosts[0] if h and h.scope.hosts else 'ESXi'),
                         'alim': r['alimentation'] or 'Off',
                         'media': (r['media'] or '').replace('\\', '/').rsplit('/', 1)[-1]})
        return {'appliance': {'nom': c.system.hostname, 'ip': etat_service.ip_admin or ''},
                'hyperviseur': {'adresse': h.address if h else '—', 'datastore': h.media_datastore if h else ''},
                'bmcs': bmcs}

    @api.get('/api/schemas/{nom}.svg')
    async def schema_svg(nom: str, request: Request, langue: str = 'fr', theme: str = ''):
        session(request)
        if nom not in ('architecture', 'liaisons', 'flux') or langue not in ('fr', 'en'):
            raise Refus(404, 'schéma inconnu')
        for sim in list(A.bmcs.values()):
            try:
                await asyncio.to_thread(sim.alimentation)
                await asyncio.to_thread(sim.materiel)
            except ErreurBmc:
                pass
        svg = getattr(schemas, nom)(donnees_schema(), langue, theme or None)
        return Response(svg, media_type='image/svg+xml', headers={'Cache-Control': 'no-store'})

    @api.get('/api/v1/ports')
    @api.get('/api/ports')
    async def ports_api(request: Request):
        """Ports ouverts à l'instant par le pare-feu de l'appliance (le tableau et les schémas des flux sont statiques :
        /static/ports-data.js, généré depuis tools/docs/ports_data.py)."""
        session(request)
        tcp, udp = ports.ports_ecoute(A.config, os.environ.get('KBMC_ADMIN_BIND', 'auto'))
        return {'ecoutes': {'tcp': sorted(tcp), 'udp': sorted(udp)}}

    @api.get('/api/ports/releve')
    async def ports_releve(request: Request):
        """Relevé interne « ss -H -tuln » de l'appliance (lecture seule), comparé au tableau des ports."""
        session(request)
        try:
            r = subprocess.run(ports.SS, capture_output=True, text=True, timeout=10)
        except (OSError, subprocess.TimeoutExpired) as e:
            log.warning('relevé des ports : %s', e)
            raise Refus(503, 'relevé des ports impossible') from None
        if r.returncode != 0:
            log.warning('relevé des ports : %s', r.stderr.strip())
            raise Refus(503, 'relevé des ports impossible')
        lignes = ports.lire_ss(r.stdout)
        d = ports.comparer(lignes, A.config, os.environ.get('KBMC_ADMIN_BIND', 'auto'))
        return {'commande': ' '.join(ports.SS), 'date': int(time.time()), 'lignes': lignes, **d}

    from . import admin_appbackup, admin_socle
    outils = types.SimpleNamespace(
        session=session, corps=corps, enregistrer=enregistrer, reauth=reauth, ouvrir_session=ouvrir_session,
        limite=limite, echec=echec, client=client, oidc=oidc, base_publique=base_publique, compte=compte)
    admin_socle.ajouter(api, A, etat_service, outils)
    admin_appbackup.ajouter(api, A, etat_service, outils)
    return api


def adresse_repond(ip: str) -> bool:
    """Vrai si l'adresse répond déjà : ping, puis entrée ARP résolue."""
    try:
        r = subprocess.run(['ping', '-c', '1', '-W', '1', ip], capture_output=True, timeout=5)
        if r.returncode == 0:
            return True
    except (OSError, subprocess.TimeoutExpired):
        pass
    try:
        with open('/proc/net/arp') as f:
            for ligne in f.readlines()[1:]:
                p = ligne.split()
                if p and p[0] == ip and p[2] != '0x0':
                    return True
    except OSError:
        pass
    try:
        socket.create_connection((ip, 443), timeout=0.5).close()
        return True
    except OSError:
        return False
