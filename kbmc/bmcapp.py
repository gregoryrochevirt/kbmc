"""Application HTTPS d'une BMC simulée, servie sur son IP dédiée : Redfish, interface web (organisée comme celle de
la solution simulée, visuels propres à kbmc) et relais de la console virtuelle.

L'interface web consomme le même Redfish que les outils (jeton de session X-Auth-Token), plus quelques points
d'accès propres à l'interface sous /kbmc/ui/ (ticket de console, capture d'écran, téléversement d'une image).
Chaque requête est journalisée (journal des requêtes de l'appliance), et les requêtes vers une ressource absente de
la personnalité sont marquées « non implémentées ».
"""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import os
import secrets
import ssl
import tempfile
import time

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response

from . import redfish, store
from .messages import langue_requete, traduire
from .engine import ErreurBmc
from .vsphere import ErreurHyperviseur

log = logging.getLogger('kbmc.bmc')
STATIQUE = os.path.join(os.path.dirname(__file__), 'static')
NOVNC = os.environ.get('KBMC_NOVNC', '/usr/share/kbmc/novnc')
SANS_AUTH = ('/redfish/v1', '/redfish/v1/', '/redfish', '/redfish/v1/odata', '/redfish/v1/$metadata')
ROLES = {'Administrator': 3, 'Operator': 2, 'ReadOnly': 1, 'None': 0}
MAX_TELEVERSEMENT = 16 << 30


def outil(ua: str) -> str:
    u = (ua or '').lower()
    for cle, nom in (('ansible', 'Ansible'), ('python-requests', 'python-requests'), ('curl', 'curl'),
                     ('redfishtool', 'redfishtool'), ('racadm', 'racadm'), ('ilorest', 'iLOrest'),
                     ('go-http', 'Go'), ('redfish-service-validator', 'DMTF validator'), ('mozilla', 'navigateur'),
                     ('python-urllib', 'python-urllib'), ('httpx', 'httpx')):
        if cle in u:
            return nom
    return ua[:40]


def creer(sim) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, redirect_slashes=False)

    def R():
        """Module Redfish de la famille simulée (kbmc.redfish pour Dell, kbmc.rf_hpe, kbmc.rf_lenovo)."""
        return sim.persona.module_rf
    tickets: dict[str, tuple[float, str]] = {}

    # ---------------------------------------------------------------- journal des requêtes
    @app.middleware('http')
    async def journal(request: Request, suite):
        t0 = time.time()
        request.state.ni = False
        # iLO et XClarity Controller : chemins Redfish insensibles à la casse (« /REDFISH/V1/systems/1 ») ; iLO : ancien
        # préfixe /rest/v1 servi comme /redfish/v1 (lu par iLOrest)
        pth = request.scope['path']
        if sim.persona.famille == 'hpe' and pth[:8].lower() == '/rest/v1':
            pth = '/redfish/v1' + pth[8:]
        if sim.persona.famille != 'dell' and pth[:8].lower() == '/redfish':
            bas = pth.lower().rstrip('/')
            pth = {'/redfish/v1/sessionservice/sessions': '/redfish/v1/SessionService/Sessions',
                   '/redfish/v1/$metadata': '/redfish/v1/$metadata'}.get(bas, '/redfish' + pth[8:])
            if pth != request.scope['path']:
                request.scope['path'] = pth
                request.scope['raw_path'] = pth.encode()
        try:
            rep = await suite(request)
        except Exception:  # noqa: BLE001
            log.exception('requête %s %s', request.method, request.url.path)
            rep = JSONResponse(redfish.erreur_json('Base.1.12.InternalError', 'The request failed due to an internal '
                                                   'service error.'), status_code=500)
        chemin = request.url.path
        if chemin.startswith(('/redfish', '/kbmc/ui/api')) or request.state.ni:
            try:
                store.x('INSERT INTO requetes(ts, bmc, proto, client, methode, chemin, statut, ms, implemente, outil) '
                        'VALUES(?,?,?,?,?,?,?,?,?,?)',
                        (t0, sim.id, 'https', request.client.host if request.client else '', request.method,
                         chemin + (('?' + request.url.query) if request.url.query else ''), rep.status_code,
                         int((time.time() - t0) * 1000), 0 if request.state.ni else 1,
                         outil(request.headers.get('user-agent', ''))))
            except Exception:  # noqa: BLE001
                log.exception('journal des requêtes')
        rep.headers['Server'] = 'HPE-iLO-Server/1.30' if sim.persona.famille == 'hpe' else 'Apache'
        rep.headers['X-Frame-Options'] = 'SAMEORIGIN'
        rep.headers['Strict-Transport-Security'] = 'max-age=63072000'
        return rep

    # ---------------------------------------------------------------- authentification
    def compte_de(request: Request):
        """(utilisateur, rôle) ou None : jeton X-Auth-Token, ou Basic."""
        j = request.headers.get('x-auth-token')
        if j:
            s = sim.session(j)
            return (s['user'], s['role']) if s else None
        h = request.headers.get('authorization', '')
        if h.lower().startswith('basic '):
            try:
                u, _, mdp = base64.b64decode(h[6:]).decode('utf-8', 'replace').partition(':')
            except ValueError:
                return None
            a = sim.authentifier(u, mdp)
            if a:
                return a.username, a.role
            sim.lc('USR0031', f'Unable to log in for {u} from {request.client.host if request.client else "?"}.',
                   'Warning', categorie='Audit')
        return None

    def refus(statut=401):
        if statut == 401:
            return JSONResponse(redfish.erreur_json('Base.1.12.NoValidSession', 'There is no valid session '
                                                    'established with the implementation.'), status_code=401,
                                headers={'WWW-Authenticate': 'Basic realm="RedfishService"'})
        return JSONResponse(redfish.erreur_json('Base.1.12.InsufficientPrivilege', 'There are insufficient '
                                                'privileges for the account or credentials associated with the '
                                                'current session to perform the requested operation.'),
                            status_code=403)

    def reponse_erreur(e: ErreurBmc):
        return JSONResponse(redfish.erreur_json(e.msgid, e.message, e.args_msg), status_code=e.statut)

    async def corps_json(request: Request):
        b = await request.body()
        if not b:
            return {}
        try:
            d = json.loads(b)
        except ValueError:
            raise ErreurBmc('The request body submitted was malformed JSON and could not be parsed by the receiving '
                            'service.', 'Base.1.12.MalformedJSON', 400) from None
        if not isinstance(d, dict):
            raise ErreurBmc('The request body submitted was malformed JSON.', 'Base.1.12.MalformedJSON', 400)
        return d

    # ---------------------------------------------------------------- Redfish
    @app.get('/redfish/v1/$metadata')
    async def metadata():
        return Response(R().metadata(), media_type='application/xml')

    @app.post('/redfish/v1/SessionService/Sessions')
    @app.post('/redfish/v1/SessionService/Sessions/')
    async def ouvrir_session(request: Request):
        if not sim.cfg.services.redfish:
            return refus(401)
        try:
            d = await corps_json(request)
        except ErreurBmc as e:
            return reponse_erreur(e)
        a = sim.authentifier(str(d.get('UserName', '')), str(d.get('Password', '')))
        ip = request.client.host if request.client else '?'
        if not a:
            sim.lc('USR0031', f'Unable to log in for {d.get("UserName", "")} from {ip} using REDFISH.', 'Warning')
            await asyncio.sleep(1)
            return refus(401)
        try:
            jeton, s = sim.ouvrir_session(a, ip)
        except ErreurBmc as e:
            return reponse_erreur(e)
        loc = f'/redfish/v1/SessionService/Sessions/{s["id"]}'
        corps = R().session_rf(sim, loc, s['id'])
        if sim.persona.variante.get('slash'):
            loc += '/'
        return JSONResponse(corps, status_code=201, headers={'X-Auth-Token': jeton, 'Location': loc,
                                                              'OData-Version': '4.0'})

    @app.api_route('/redfish/{reste:path}', methods=['GET', 'POST', 'PATCH', 'PUT', 'DELETE', 'HEAD'])
    async def redfish_tout(reste: str, request: Request):
        p = '/redfish/' + reste
        if not sim.cfg.services.redfish:
            return refus(401)
        pn = p.rstrip('/') or '/redfish/v1'
        auth = None
        if pn not in SANS_AUTH:
            auth = compte_de(request)
            if auth is None:
                return refus(401)
        agent = f'{auth[0]}' if auth else ''
        m = request.method
        try:
            if m in ('GET', 'HEAD'):
                r = await asyncio.to_thread(R().lire, sim, pn)
                if '__brut__' in r:           # export SCP local : contenu brut renvoyé par la tâche
                    return Response(r['__brut__'], media_type='application/xml')
                r = await asyncio.to_thread(filtrer, r, request, sim)
                etag = 'W/"' + str(abs(hash(json.dumps(r, sort_keys=True, default=str))) % 10 ** 10) + '"'
                return JSONResponse(r, headers={'OData-Version': '4.0', 'ETag': etag, 'Allow': 'GET'})
            if ROLES.get(auth[1] if auth else 'None', 0) < 2:
                return refus(403)
            if m == 'DELETE':
                return await supprimer(pn, auth)
            d = await corps_json(request)
            if pn.startswith('/redfish/v1/AccountService/Accounts') and ROLES[auth[1]] < 3:
                return refus(403)
            if m == 'POST':
                st, corps, ent = await asyncio.to_thread(R().poster, sim, pn, d, agent)
            elif m in ('PATCH', 'PUT'):
                st, corps, ent = await asyncio.to_thread(R().modifier, sim, pn, d, agent)
            else:
                raise redfish.NonImplemente(pn)
            if corps is None:
                return Response(status_code=st, headers=ent)
            return JSONResponse(corps, status_code=st, headers=ent)
        except redfish.NonImplemente:
            request.state.ni = True
            if m in ('GET', 'HEAD'):
                return JSONResponse(redfish.erreur_json('Base.1.12.ResourceMissingAtURI', f'The resource at the URI '
                                                        f'{pn} was not found.', [pn]), status_code=404)
            return JSONResponse(redfish.erreur_json('Base.1.12.ActionNotSupported', f'The action {pn} is not '
                                                    f'supported by the resource.', [pn]), status_code=405)
        except ErreurBmc as e:
            return reponse_erreur(e)
        except ErreurHyperviseur as e:
            return reponse_erreur(ErreurBmc(str(e), 'Base.1.12.InternalError', 500))

    async def supprimer(pn: str, auth):
        import re
        m = re.fullmatch(r'/redfish/v1/SessionService/Sessions/(\w+)', pn, re.I)
        if m:
            for j, s in list(sim.sessions.items()):
                if s['id'] == m.group(1):
                    sim.sessions.pop(j)
                    return Response(status_code=200)
            return JSONResponse(redfish.erreur_json('Base.1.12.ResourceMissingAtURI', f'The resource at the URI {pn} '
                                                    'was not found.', [pn]), status_code=404)
        st = await asyncio.to_thread(R().supprimer, sim, pn, auth[0])
        return Response(status_code=st)

    # ---------------------------------------------------------------- interface web
    @app.get('/')
    @app.get('/index.html')
    async def accueil():
        return FileResponse(os.path.join(STATIQUE, sim.persona.ui, 'index.html'),
                            headers={'Cache-Control': 'no-cache', 'Content-Security-Policy': CSP})

    @app.get('/static/{fichier:path}')
    async def statique(fichier: str, request: Request):
        if fichier.startswith('novnc/'):
            base, rel = NOVNC, fichier[6:]
        elif fichier.startswith('commun/'):
            base, rel = os.path.join(STATIQUE, 'commun'), fichier[7:]
        else:
            base, rel = os.path.join(STATIQUE, sim.persona.ui), fichier
            if not os.path.isfile(os.path.join(base, rel)):      # fichiers communs : console, styles de base
                base = os.path.join(STATIQUE, 'commun')
        f = os.path.realpath(os.path.join(base, rel))
        if not f.startswith(os.path.realpath(base) + os.sep) or not os.path.isfile(f):
            request.state.ni = True
            return PlainTextResponse('introuvable', status_code=404)
        return FileResponse(f, headers={'Cache-Control': 'max-age=300'})

    @app.get('/kbmc/ui/info')
    async def info():
        """Informations publiques de la page de connexion et du bandeau (sans secret)."""
        P = sim.persona
        return {'solution': P.nom, 'id_solution': P.id, 'famille': P.famille, 'produit': P.produit,
                'editeur': P.editeur, 'modele': sim.cfg.model, 'nom': sim.cfg.network.hostname,
                'service_tag': sim.cfg.service_tag, 'vm': sim.vm, 'firmware': sim.cfg.firmware,
                'kbmc': redfish.VERSION, 'ip': sim.ip, 'licence': P.licences[sim.cfg.license],
                'licence_media': sim.licence_media(), 'variante': P.variante,
                'admin': f'https://{sim.app.ip_admin}/#/a-propos' if getattr(sim.app, 'ip_admin', '') else ''}

    def exiger(request: Request, niveau: int = 1):
        a = compte_de(request)
        if a is None:
            raise PermissionError(401)
        if ROLES.get(a[1], 0) < niveau:
            raise PermissionError(403)
        return a

    @app.exception_handler(PermissionError)
    async def _perm(request: Request, e: PermissionError):
        return refus(e.args[0] if e.args else 401)

    @app.exception_handler(ErreurBmc)
    async def _err(request: Request, e: ErreurBmc):
        return reponse_erreur(e)

    @app.get('/kbmc/ui/api/etat')
    async def etat(request: Request):
        exiger(request)
        lg = langue_requete(request)
        m = {k: {kk: (traduire(vv, lg) if kk == 'erreur' and vv else vv) for kk, vv in v.items() if kk not in ('user',)}
             for k, v in sim.etat['vmedia'].items()}
        return {'vmedia': m, 'boot': sim.etat['boot'], 'bios_pending': sim.etat['bios_pending'],
                'notes': sim.etat['notes'][-20:], 'licence': sim.cfg.license}

    @app.post('/kbmc/ui/api/notes')
    async def note(request: Request):
        a = exiger(request, 2)
        d = await corps_json(request)
        t = str(d.get('texte', ''))[:255]
        if t:
            sim.etat['notes'].append({'ts': time.time(), 'user': a[0], 'texte': t})
            sim.etat['notes'] = sim.etat['notes'][-50:]
            sim.sauver()
        return {'ok': True}

    @app.get('/kbmc/ui/api/capture')
    async def capture(request: Request):
        exiger(request)
        try:
            png = await asyncio.to_thread(sim.hyp.capture_ecran, sim.vm)
        except ErreurHyperviseur as e:
            return JSONResponse({'erreur': traduire(str(e), langue_requete(request))}, status_code=409)
        return Response(png, media_type='image/png', headers={'Cache-Control': 'no-store'})

    @app.post('/kbmc/ui/api/console/ticket')
    async def ticket_console(request: Request):
        a = exiger(request, 2)
        if not sim.licence_media():
            return reponse_erreur(sim.erreur('licence_console'))
        if sim.alimentation() != 'On':
            return reponse_erreur(sim.erreur('console_eteint'))
        t = secrets.token_urlsafe(24)
        for k, (ts, _) in list(tickets.items()):
            if time.time() - ts > 60:
                tickets.pop(k, None)
        tickets[t] = (time.time(), a[0])
        return {'ticket': t}

    @app.websocket('/kbmc/ui/console')
    async def console(ws: WebSocket):
        t = ws.query_params.get('ticket', '')
        ent = tickets.pop(t, None)
        if not ent or time.time() - ent[0] > 60:
            await ws.close(code=4401)
            return
        proto = 'binary' if 'binary' in (ws.headers.get('sec-websocket-protocol') or '') else None
        await ws.accept(subprotocol=proto)
        import websockets
        try:
            tk = await asyncio.to_thread(sim.hyp.ticket_console, sim.vm)
        except ErreurHyperviseur as e:
            await ws.close(code=4409, reason=str(e)[:100])
            return
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        sim.lc('VRM0050', f'Virtual Console session started by {ent[1]}.', categorie='Audit', agent=ent[1])
        try:
            async with websockets.connect(f'wss://{tk["hote"]}:{tk["port"]}/ticket/{tk["ticket"]}', ssl=ctx,
                                          subprotocols=['binary'], max_size=None, open_timeout=15,
                                          # le service WebMKS de l'hôte ne répond pas aux trames ping : sans ceci la
                                          # bibliothèque coupe la console au bout d'une vingtaine de secondes
                                          ping_interval=None) as amont:
                async def vers_hote():
                    while True:
                        m = await ws.receive()
                        if m['type'] == 'websocket.disconnect':
                            return
                        b = m.get('bytes')
                        if b is None and m.get('text') is not None:
                            b = m['text'].encode()
                        if b:
                            await amont.send(b)

                async def vers_client():
                    async for m in amont:
                        await ws.send_bytes(m if isinstance(m, bytes) else m.encode())

                fin, reste = await asyncio.wait([asyncio.create_task(vers_hote()),
                                                 asyncio.create_task(vers_client())],
                                                return_when=asyncio.FIRST_COMPLETED)
                for x in reste:
                    x.cancel()
        except (WebSocketDisconnect, OSError, websockets.WebSocketException) as e:
            log.info('console %s : %s', sim.id, e)
        finally:
            try:
                await ws.close()
            except RuntimeError:
                pass
            sim.lc('VRM0051', f'Virtual Console session ended ({ent[1]}).', categorie='Audit', agent=ent[1])

    @app.post('/kbmc/ui/api/televerser')
    async def televerser(request: Request):
        """Image du poste (console virtuelle > Connect Virtual Media > Map CD/DVD), envoyée en flux brut."""
        a = exiger(request, 2)
        nom = os.path.basename(request.query_params.get('nom', 'image.iso'))[:200] or 'image.iso'
        if not nom.lower().endswith(('.iso', '.img')):
            return reponse_erreur(sim.erreur('media_format'))
        fd, tmp = tempfile.mkstemp(prefix='up-', dir=sim.app.cache.dossier)
        n = 0
        try:
            with os.fdopen(fd, 'wb') as f:
                async for b in request.stream():
                    n += len(b)
                    if n > MAX_TELEVERSEMENT:
                        raise sim.erreur('media_format', statut=413)
                    f.write(b)
            await asyncio.to_thread(sim.televerser, tmp, nom, a[0])
        except ErreurBmc as e:
            if os.path.exists(tmp):
                os.unlink(tmp)
            return reponse_erreur(e)
        return {'ok': True, 'octets': n}

    @app.get('/kbmc/ui/api/certificat')
    async def certificat(request: Request):
        exiger(request)
        from . import crypto
        pem, _ = await asyncio.to_thread(sim.app.certificat, sim.id)
        return {'pem': pem, **crypto.infos_certificat(pem), 'mode': sim.cfg.certificate.mode}

    @app.post('/kbmc/ui/api/certificat')
    async def certificat_changer(request: Request):
        """Régénérer un auto-signé, ou importer certificat + clé (PEM). Appliqué à l'écoute HTTPS de cette BMC."""
        a = exiger(request, 3)
        d = await corps_json(request)
        from . import configfile as cf, crypto
        cfg, sec = sim.app.copie()
        b = next(x for x in cfg.bmcs if x.id == sim.id)
        if d.get('action') == 'regenerer':
            cert, cle = crypto.certificat_autosigne(b.network.hostname, sim.ip, [b.network.hostname])
            b.certificate = cf.BmcCertificate(mode='self-signed', pem=cert)
        elif d.get('action') == 'importer':
            cert, cle = str(d.get('certificat', '')).strip() + '\n', str(d.get('cle', '')).strip() + '\n'
            try:
                crypto.verifier_paire(cert, cle)
                b.certificate = cf.BmcCertificate(mode='imported', pem=cert)
            except (ValueError, TypeError) as e:
                return reponse_erreur(sim.erreur('certificat', e))
        else:
            return reponse_erreur(ErreurBmc('action attendue : regenerer | importer', 'Base.1.12.PropertyMissing', 400))
        sec.bmc_keys[sim.id] = cle
        await asyncio.to_thread(sim.app.enregistrer, cfg, sec, f'bmc:{sim.id}:{a[0]}', 'bmc.certificat',
                                {'action': d.get('action')})
        sim.lc('RAC0505', 'A new SSL certificate was applied to the web server.', categorie='Configuration',
               agent=a[0])
        return {'ok': True}

    # ---------------------------------------------------------------- gestes de l'interface hors Redfish
    # (interface IMM2, dont le Redfish ne porte ni média virtuel ni journaux ; commun à toutes les familles)
    @app.post('/kbmc/ui/api/media')
    async def media_ui(request: Request):
        a = exiger(request, 2)
        d = await corps_json(request)
        emp = str(d.get('emplacement', '1'))
        if emp not in ('1', '2'):
            raise ErreurBmc('emplacement : 1 ou 2', 'Base.1.12.PropertyValueNotInList', 400)
        if d.get('action') == 'ejecter':
            await asyncio.to_thread(sim.ejecter, emp, a[0])
        else:
            img = str(d.get('image', '')).strip()
            if not img:
                raise ErreurBmc('The image location is required.', 'Base.1.12.PropertyMissing', 400, ['image'])
            await asyncio.to_thread(sim.inserer, emp, img, str(d.get('utilisateur', '')), str(d.get('mdp', '')),
                                    str(d.get('domaine', '')), a[0])
        return {'ok': True}

    @app.post('/kbmc/ui/api/demarrage')
    async def demarrage_ui(request: Request):
        a = exiger(request, 2)
        d = await corps_json(request)
        cible = str(d.get('cible', 'None'))
        await asyncio.to_thread(sim.regler_demarrage, cible, 'Disabled' if cible == 'None' else
                                str(d.get('active', 'Once')), None, a[0])
        return {'ok': True, 'boot': sim.etat['boot']}

    @app.post('/kbmc/ui/api/alimentation')
    async def alimentation_ui(request: Request):
        a = exiger(request, 2)
        d = await corps_json(request)
        fait = await asyncio.to_thread(sim.reset, str(d.get('type', '')), a[0])
        return {'ok': True, 'fait': fait}

    @app.get('/kbmc/ui/api/journal')
    async def journal_ui(request: Request, type: str = 'sel', limite: int = 200):
        exiger(request)
        if type not in ('sel', 'lc'):
            raise ErreurBmc('type : sel | lc', 'Base.1.12.PropertyValueNotInList', 400)
        from .engine import maintenant_iso
        return [{'id': e['id'], 'date': maintenant_iso(e['ts']), 'severite': e['severite'], 'msgid': e['msgid'],
                 'message': e['message'], 'agent': e['agent']} for e in sim.entrees(type, max(1, min(limite, 1000)))]

    @app.get('/kbmc/ui/api/bmc')
    async def bmc_ui(request: Request):
        exiger(request)
        a = await asyncio.to_thread(sim.attributs)
        hw = {}
        try:
            hw = await asyncio.to_thread(sim.materiel)
        except ErreurBmc:
            pass
        return {'attributs': {k: v for k, v in a.items() if 'Password' not in k}, 'alimentation': sim.alimentation(),
                'comptes': [{'slot': x.slot, 'utilisateur': x.username, 'role': x.role, 'actif': x.enabled}
                            for x in sim.cfg.accounts],
                'materiel': {k: hw.get(k) for k in ('vcpu', 'coeurs_par_socket', 'memoire_mo', 'firmware', 'uuid')},
                'disques': [{'octets': d['octets']} for d in hw.get('disques', [])],
                'cartes': [{'mac': c['mac'], 'connecte': c['connecte']} for c in hw.get('cartes', [])]}

    @app.get('/favicon.ico')
    async def favicon():
        return FileResponse(os.path.join(STATIQUE, 'commun', 'favicon.svg'), media_type='image/svg+xml')

    @app.api_route('/{reste:path}', methods=['GET', 'POST', 'PUT', 'PATCH', 'DELETE'])
    async def attrape_tout(reste: str, request: Request):
        request.state.ni = True
        return PlainTextResponse('Not Found', status_code=404)

    return app


CSP = ("default-src 'self'; img-src 'self' data: blob:; style-src 'self'; script-src 'self'; "
       "connect-src 'self' wss: ws:; frame-ancestors 'self'; base-uri 'none'; form-action 'self'")


def filtrer(r: dict, request: Request, sim=None) -> dict:
    """Paramètres de requête Redfish servis par iDRAC 9 : $expand (*, . ou ~ ; un niveau, « $levels=1 ») développe
    les membres et liens de la ressource ; $select garde les propriétés nommées (chemins « A/B » admis)."""
    q = request.query_params
    if '$expand' in q and isinstance(r, dict) and sim is not None:
        r = developper(r, sim)
    if '$select' in q and isinstance(r, dict):
        r = selectionner(r, [x.strip() for x in q['$select'].split(',') if x.strip()])
    return r


def developper(r: dict, sim) -> dict:
    def lien(v):
        if isinstance(v, dict) and set(v) == {'@odata.id'} and v['@odata.id'].startswith('/redfish/v1'):
            try:
                return sim.persona.module_rf.lire(sim, v['@odata.id'].split('#')[0])
            except (redfish.NonImplemente, ErreurBmc):
                return v
        return v
    out = {}
    for k, v in r.items():
        if k.startswith('@') or k in ('Links', 'Actions', 'Oem'):
            out[k] = v
        elif isinstance(v, list):
            out[k] = [lien(x) for x in v]
        else:
            out[k] = lien(v)
    return out


def selectionner(r: dict, chemins: list[str]) -> dict:
    out = {k: v for k, v in r.items() if k.startswith('@odata')}
    for c in chemins:
        parties = c.split('/')
        src, dst = r, out
        for i, part in enumerate(parties):
            if not isinstance(src, dict) or part not in src:
                break
            if i == len(parties) - 1:
                dst[part] = src[part]
            else:
                dst = dst.setdefault(part, {})
                src = src[part]
    return out
