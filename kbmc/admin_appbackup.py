"""API de la sauvegarde de l'application (/api/v1/appbackup, norme commune .kbak) et étape « Restaurer une
sauvegarde » de l'assistant de premier démarrage (/api/v1/setup/restore*).

Rôle administrateur pour tout ; restauration avec ré-authentification (code TOTP frais si le compte a la double
authentification, sinon mot de passe ; session Active Directory : mot de passe ; Keycloak : session de moins de
5 minutes). Chaque action est inscrite au journal d'audit (appbackup.*).
"""
from __future__ import annotations

import asyncio
import os
import time

from fastapi import Request
from fastapi.responses import FileResponse, JSONResponse

from . import acces, appbackup as ab, crypto, store
from .messages import langue_requete
from .sauvegarde import Sauvegardes

LIMITE_DEPOT = 8 << 30                # fichier .kbak envoyé par le navigateur
STATUTS = {'phrase': 400, 'phrase_courte': 400, 'magic': 400, 'entete': 400, 'tronque': 400, 'integrite': 400,
           'appli': 409, 'version': 409, 'champ': 400, 'nom': 400, 'destination': 502, 'outil': 503}
REAUTH_STRICTE = 'Restauration : confirmer avec le code TOTP (compte avec double authentification) ou le mot de passe.'


def ajouter(api, A, etat_service, h):
    from .admin import Refus

    S = getattr(etat_service, 'sauvegardes', None)
    if S is None:
        S = Sauvegardes(A, etat_service)
        try:
            etat_service.sauvegardes = S
        except AttributeError:
            pass

    @api.exception_handler(ab.ErreurSauvegarde)
    async def _erreur(request: Request, e: ab.ErreurSauvegarde):
        return JSONResponse({'detail': e.message('fr'), 'key': f'appbackup.{e.code}',
                             'erreur': e.message(langue_requete(request))}, status_code=STATUTS.get(e.code, 400))

    def reauth_stricte(s: dict, d: dict):
        """Compte local avec TOTP : code TOTP exigé ; compte local sans TOTP : mot de passe ; sinon règle commune."""
        c = h.compte(s['utilisateur']) if (s.get('methode') or 'local') == 'local' else None
        if c is None:
            return h.reauth(s, d)
        if c['totp']:
            if crypto.totp_check(c['totp'], str(d.get('code', '') or '')):
                return
        elif crypto.check_password(str(d.get('password', '') or d.get('mot_de_passe', '')), c['hash']):
            return
        raise Refus(401, REAUTH_STRICTE, 'auth.reauth')

    def phrase_de(d: dict) -> str:
        p = d.get('passphrase')
        if not isinstance(p, str) or not p:
            raise ab.ErreurSauvegarde('phrase_courte', min=ab.PHRASE_MIN)
        return p

    def fichier(d: dict, mdp_dest: str | None = None, dest: dict | None = None) -> str:
        """Fichier choisi : sauvegarde locale ou reçue (source « local »), ou récupérée sur la destination."""
        nom = ab.nom_valide(str(d.get('name', '')))
        if d.get('source') == 'remote':
            return S.recuperer(nom, dest, mdp_dest)
        try:
            return S.chemin_local(nom)
        except FileNotFoundError:
            raise Refus(404, 'sauvegarde introuvable') from None

    async def deposer(request: Request) -> dict:
        n = int(request.headers.get('content-length') or 0)
        if n > LIMITE_DEPOT:
            raise Refus(413, 'fichier trop gros')
        nom = ab.nom_valide(os.path.basename(request.headers.get('x-kbmc-fichier', '').strip()))
        chemin = os.path.join(S.dossier_recus(), nom)
        taille = 0
        with open(chemin + '.partiel', 'wb') as f:
            os.fchmod(f.fileno(), 0o600)
            async for bloc in request.stream():
                taille += len(bloc)
                if taille > LIMITE_DEPOT:
                    f.close()
                    os.unlink(chemin + '.partiel')
                    raise Refus(413, 'fichier trop gros')
                f.write(bloc)
        try:
            entete = ab.lire_entete(chemin + '.partiel')
        except ab.ErreurSauvegarde:
            os.unlink(chemin + '.partiel')
            raise
        os.replace(chemin + '.partiel', chemin)
        return {'name': nom, 'size': taille, 'app': entete['app'], 'version': entete['version'],
                'created': entete['created'], 'host': entete['host']}

    # ================================================================ Administration › Sauvegarde de l'application
    @api.get('/api/v1/appbackup')
    async def lire(request: Request):
        h.session(request, 'admin')
        return {'settings': S.vue_reglages(), 'local': S.lister_local(), 'status': S.resume(),
                'ports': ab.PORTS_DESTINATION, 'retention_local': 5}

    @api.get('/api/v1/appbackup/remote')
    async def distants(request: Request):
        h.session(request, 'admin')
        if not S.destination_reglee():
            raise Refus(400, 'aucune destination réglée')
        return {'destination': S.destination().decrire(), 'files': await asyncio.to_thread(S.destination().lister)}

    @api.post('/api/v1/appbackup/run')
    async def lancer(request: Request):
        s = h.session(request, 'admin')
        d = await h.corps(request)
        envoyer = None if d.get('send', True) else False
        res = await asyncio.to_thread(S.lancer, s['utilisateur'], False, envoyer)
        if not res['ok']:
            return JSONResponse({**res, 'erreur': res['erreur_en'] if langue_requete(request) == 'en' else res['erreur']},
                                status_code=502 if res.get('code') == 'destination' else 500)
        return res

    @api.get('/api/v1/appbackup/files/{nom}')
    async def telecharger(nom: str, request: Request):
        s = h.session(request, 'admin')
        try:
            p = S.chemin_local(nom)
        except FileNotFoundError:
            raise Refus(404, 'sauvegarde introuvable') from None
        store.audit(s['utilisateur'], 'appbackup.download', nom)
        return FileResponse(p, media_type='application/octet-stream', filename=nom)

    @api.get('/api/v1/appbackup/remote/{nom}')
    async def telecharger_distant(nom: str, request: Request):
        s = h.session(request, 'admin')
        p = await asyncio.to_thread(S.recuperer, nom)
        store.audit(s['utilisateur'], 'appbackup.download', nom, {'source': 'destination'})
        return FileResponse(p, media_type='application/octet-stream', filename=nom)

    @api.delete('/api/v1/appbackup/files/{nom}')
    async def supprimer(nom: str, request: Request):
        s = h.session(request, 'admin')
        try:
            p = S.chemin_local(nom)
        except FileNotFoundError:
            raise Refus(404, 'sauvegarde introuvable') from None
        os.unlink(p)
        store.audit(s['utilisateur'], 'appbackup.delete', nom)
        return {'ok': True}

    @api.post('/api/v1/appbackup/upload')
    async def envoyer(request: Request):
        s = h.session(request, 'admin')
        r = await deposer(request)
        store.audit(s['utilisateur'], 'appbackup.upload', r['name'], {'taille': r['size']})
        return r

    @api.post('/api/v1/appbackup/preview')
    async def apercu(request: Request):
        s = h.session(request, 'admin')
        d = await h.corps(request)
        p = await asyncio.to_thread(fichier, d)
        r = await asyncio.to_thread(S.apercu, p, phrase_de(d))
        store.audit(s['utilisateur'], 'appbackup.preview', os.path.basename(p))
        return r

    @api.post('/api/v1/appbackup/restore')
    async def restaurer(request: Request):
        s = h.session(request, 'admin')
        d = await h.corps(request)
        reauth_stricte(s, d)
        phrase = phrase_de(d)
        p = await asyncio.to_thread(fichier, d)
        try:
            r = await asyncio.to_thread(S.restaurer, p, phrase, s['utilisateur'])
        except ab.ErreurSauvegarde as e:
            store.audit(s['utilisateur'], 'appbackup.restore', os.path.basename(p), {'erreur': e.message('fr')},
                        resultat='echec')
            raise
        return {'ok': True, **r}

    @api.get('/api/v1/appbackup/settings')
    async def reglages(request: Request):
        h.session(request, 'admin')
        return S.vue_reglages()

    @api.put('/api/v1/appbackup/settings')
    async def poser(request: Request):
        s = h.session(request, 'admin')
        d = await h.corps(request)
        mdp = d.pop('password', None)
        phrase = d.pop('passphrase', None)
        r = S.poser_reglages(d, mdp, phrase)
        store.audit(s['utilisateur'], 'appbackup.settings',
                    r['destination']['type'] if r['destination'].get('hote') else '',
                    {'actif': r['actif'], 'frequence': r['frequence'], 'heure': r['heure'], 'jour': r['jour'],
                     'retention': r['retention'], 'destination': S.destination().decrire() if r['destination'].get('hote')
                     else None, 'mot_de_passe_change': mdp is not None, 'phrase_changee': phrase is not None})
        return S.vue_reglages()

    @api.post('/api/v1/appbackup/test')
    async def tester(request: Request):
        s = h.session(request, 'admin')
        d = await h.corps(request)
        dest = d.get('destination') if isinstance(d.get('destination'), dict) else None
        if dest is None and not S.destination_reglee():
            raise Refus(400, 'aucune destination réglée')
        try:
            r = await asyncio.to_thread(lambda: S.destination(dest, d.get('password') or None).tester())
        except ab.ErreurSauvegarde as e:
            store.audit(s['utilisateur'], 'appbackup.test', '', {'erreur': e.message('fr')}, resultat='echec')
            raise
        store.audit(s['utilisateur'], 'appbackup.test', r['destination'])
        return r

    # ================================================================ assistant : « Restaurer une sauvegarde »
    def droit_assistant(request: Request, d: dict) -> str:
        """Appliance sans compte : jeton d'enrôlement (code de la console) ; compte créé : session admin pendant
        l'assistant. Rend l'acteur pour l'audit."""
        if A.config.admin.password_hash is None:
            j = str(d.get('session', '') or request.headers.get('x-kbmc-setup', ''))
            att = (store.kv_get(f'setup:{j}') or store.kv_get(f'enrolement:{j}')) if j else None
            if not att or time.time() - att['ts'] > 900:
                raise Refus(400, acces.EXPIRE)
            store.CONTEXTE.set({'methode': 'enrolement', 'adresse': h.client(request)})
            return 'enrolement'
        s = h.session(request, 'admin')
        if not store.kv_get(acces.ASSISTANT):
            raise Refus(409, 'assistant de premier démarrage terminé : Administration › Sauvegarde de l\'application')
        return s['utilisateur']

    def dest_assistant(d: dict) -> tuple[dict, str]:
        dest = d.get('destination')
        if not isinstance(dest, dict):
            raise ab.ErreurSauvegarde('champ', champ='destination')
        return ab.valider_destination(dest), str(d.get('password', '') or '')

    @api.post('/api/v1/setup/restore/upload')
    async def setup_depot(request: Request):
        qui = droit_assistant(request, {})
        r = await deposer(request)
        store.audit(qui, 'appbackup.upload', r['name'], {'taille': r['size'], 'assistant': True})
        return r

    @api.post('/api/v1/setup/restore/remote')
    async def setup_distants(request: Request):
        d = await h.corps(request)
        droit_assistant(request, d)
        dest, mdp = dest_assistant(d)
        x = ab.Destination(dest, mdp, dossier_etat=S.dossier_local())
        return {'destination': x.decrire(), 'files': await asyncio.to_thread(x.lister)}

    @api.post('/api/v1/setup/restore')
    async def setup_restaurer(request: Request):
        d = await h.corps(request)
        qui = droit_assistant(request, d)
        phrase = phrase_de(d)
        if d.get('source') == 'remote':
            dest, mdp = dest_assistant(d)
            p = await asyncio.to_thread(fichier, d, mdp, dest)
        else:
            p = await asyncio.to_thread(fichier, {**d, 'source': 'local'})
        if d.get('preview'):
            return await asyncio.to_thread(S.apercu, p, phrase)
        try:
            r = await asyncio.to_thread(S.restaurer, p, phrase, qui)
        except ab.ErreurSauvegarde as e:
            store.audit(qui, 'appbackup.restore', os.path.basename(p), {'erreur': e.message('fr'), 'assistant': True},
                        resultat='echec')
            raise
        return {'ok': True, **r}
