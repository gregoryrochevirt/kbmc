"""Pages communes de l'administration des applis locales (règle commune du projet), ajoutées à l'API de admin.py :
Accès & sécurité (Keycloak, Active Directory, jetons d'API), assistant de premier démarrage (/api/v1/setup/*),
Système (machine, réseau, certificat HTTPS, alimentation), Mises à jour, révisions de la configuration, Alertes,
Journaux (syslog distant, paquet de support).

Les actions root (redémarrer, éteindre, relancer le service, installer une mise à jour) passent par une demande
déposée dans le dossier de l'état (systeme.demander) et exécutée par kbmc-ctl (unité kbmc-action.path).
"""
from __future__ import annotations

import asyncio
import io
import json
import os
import secrets
import tarfile
import time

from fastapi import Request
from fastapi.responses import RedirectResponse, Response

from . import VERSION, acces, alertes, annuaire, configfile as cf, crypto, maj, store, systeme

LIMITE_DEPOT = 64 << 20


def ajouter(api, A, etat_service, h):
    from .admin import Refus, a_propos

    def maj_dossier() -> str:
        d = os.path.join(A.dossier, 'maj')
        os.makedirs(d, mode=0o700, exist_ok=True)
        return d

    def tls_fichiers() -> tuple[str, str]:
        return os.path.join(A.dossier, 'tls', 'admin.crt'), os.path.join(A.dossier, 'tls', 'admin.key')

    def demande_root(action: str, **params):
        try:
            systeme.demander(A.dossier, action, **params)
        except OSError as e:
            raise Refus(503, f'demande impossible : {e}') from None

    def banniere():
        try:        # bannière de la console réécrite par root (kbmc-systeme.path), avec l'empreinte du certificat
            with open(os.path.join(A.dossier, 'systeme.demande'), 'w') as f:
                f.write(str(time.time()))
        except OSError:
            pass

    def sans_secret(m) -> dict:
        return m.model_dump(mode='json')

    def syslog():
        return getattr(etat_service, 'syslog', None)

    def tampon():
        return getattr(etat_service, 'tampon', None)

    # ================================================================ Accès & sécurité
    def etat_acces() -> dict:
        c, sec = A.config, A.secrets
        return {'oidc': {**sans_secret(c.access.oidc), 'secret_defini': bool(sec.oidc_client_secret),
                         'retour': '/auth/callback'},
                'ad': {**sans_secret(c.access.ad), 'secret_defini': bool(sec.ad_bind_password)},
                'local': {'actif': True},
                'ssh': {'disponible': False, 'compte_console': acces.COMPTE_CONSOLE},
                'roles': list(cf.ROLES_ADMIN)}

    @api.get('/api/v1/access')
    async def access(request: Request):
        h.session(request, 'admin')
        return etat_acces()

    async def poser(request: Request, quoi: str):
        s = h.session(request, 'admin')
        d = await h.corps(request)
        secret = d.pop('client_secret' if quoi == 'oidc' else 'bind_password', None)
        cfg, sec = A.copie()
        modele = cf.Oidc if quoi == 'oidc' else cf.ActiveDirectory
        actuel = getattr(cfg.access, quoi).model_dump()
        setattr(cfg.access, quoi, modele.model_validate({**actuel, **d}))
        if secret:
            if len(str(secret)) > 500:
                raise Refus(400, 'secret trop long (500 caractères au plus)')
            if quoi == 'oidc':
                sec.oidc_client_secret = str(secret)
            else:
                sec.ad_bind_password = str(secret)
        h.enregistrer(cfg, sec, s, f'access.{quoi}', {'actif': getattr(cfg.access, quoi).enabled,
                                                      'secret_change': bool(secret)})
        return etat_acces()

    @api.put('/api/v1/access/oidc')
    async def access_oidc(request: Request):
        return await poser(request, 'oidc')

    @api.put('/api/v1/access/ad')
    async def access_ad(request: Request):
        return await poser(request, 'ad')

    @api.put('/api/v1/setup/access')
    async def setup_access(request: Request):
        """Étape « Accès centralisé » de l'assistant : {oidc?, ad?} (mêmes champs que les deux PUT ci-dessus)."""
        s = h.session(request, 'admin')
        d = await h.corps(request)
        cfg, sec = A.copie()
        for quoi, modele, cle in (('oidc', cf.Oidc, 'client_secret'), ('ad', cf.ActiveDirectory, 'bind_password')):
            if isinstance(d.get(quoi), dict):
                x = dict(d[quoi])
                secret = x.pop(cle, None)
                setattr(cfg.access, quoi, modele.model_validate({**getattr(cfg.access, quoi).model_dump(), **x}))
                if secret:
                    setattr(sec, 'oidc_client_secret' if quoi == 'oidc' else 'ad_bind_password', str(secret)[:500])
        h.enregistrer(cfg, sec, s, 'access.setup', {'oidc': cfg.access.oidc.enabled, 'ad': cfg.access.ad.enabled})
        return {'ok': True}

    @api.post('/api/v1/access/oidc/test')
    async def access_oidc_test(request: Request):
        h.session(request, 'admin')
        try:
            return await asyncio.to_thread(oidc_tester)
        except annuaire.ErreurAcces as e:
            raise Refus(e.statut if e.statut != 503 else 502, e.message) from None

    def oidc_tester():
        return h.oidc.tester(A.config.access.oidc, A.secrets.oidc_client_secret)

    @api.post('/api/v1/access/ad/test')
    async def access_ad_test(request: Request):
        h.session(request, 'admin')
        d = await h.corps(request)
        try:
            return await asyncio.to_thread(annuaire.ad_tester, A.config.access.ad, A.secrets.ad_bind_password,
                                           str(d.get('username', ''))[:200], str(d.get('password', '')))
        except annuaire.ErreurAcces as e:
            raise Refus(e.statut if e.statut != 503 else 502, e.message) from None

    # ---------------------------------------------------------------- jetons d'API
    @api.get('/api/v1/access/tokens')
    async def jetons(request: Request):
        h.session(request, 'admin')
        return store.q('SELECT id, nom, role, cree, cree_par, expire, dernier FROM jetons ORDER BY cree DESC')

    @api.post('/api/v1/access/tokens')
    async def jeton_creer(request: Request):
        s = h.session(request, 'admin')
        d = await h.corps(request)
        nom = str(d.get('name', '') or d.get('nom', '')).strip()
        role = d.get('role', 'reader')
        if not (1 <= len(nom) <= 64) or any(ord(x) < 32 for x in nom):
            raise Refus(400, 'nom du jeton : 1 à 64 caractères')
        if role not in cf.ROLES_ADMIN:
            raise Refus(400, 'rôle inconnu')
        jours = d.get('days')
        if jours not in (None, '', 0):
            try:
                jours = int(jours)
            except (TypeError, ValueError):
                raise Refus(400, 'durée de validité : 1 à 3650 jours') from None
            if not 1 <= jours <= 3650:
                raise Refus(400, 'durée de validité : 1 à 3650 jours')
        if store.q('SELECT COUNT(*) AS n FROM jetons')[0]['n'] >= 100:
            raise Refus(400, '100 jetons au plus')
        valeur, jid = crypto.nouveau_jeton(), secrets.token_hex(8)
        expire = time.time() + jours * 86400 if jours else None
        store.x('INSERT INTO jetons(id, nom, role, empreinte, cree, cree_par, expire) VALUES(?,?,?,?,?,?,?)',
                (jid, nom, role, crypto.empreinte_jeton(valeur), time.time(), s['utilisateur'], expire))
        store.audit(s['utilisateur'], 'token.create', jid, {'nom': nom, 'role': role, 'expire': expire})
        return {'id': jid, 'nom': nom, 'role': role, 'expire': expire, 'valeur': valeur}

    @api.delete('/api/v1/access/tokens/{jid}')
    async def jeton_revoquer(jid: str, request: Request):
        s = h.session(request, 'admin')
        if not store.q('SELECT id FROM jetons WHERE id=?', (jid,)):
            raise Refus(404, 'jeton inconnu')
        store.x('DELETE FROM jetons WHERE id=?', (jid,))
        store.audit(s['utilisateur'], 'token.revoke', jid)
        return {'ok': True}

    # ---------------------------------------------------------------- Keycloak : connexion
    @api.get('/auth/oidc')
    async def auth_oidc(request: Request):
        try:
            url = await asyncio.to_thread(h.oidc.url, A.config.access.oidc, h.base_publique(request))
        except annuaire.ErreurAcces as e:
            return RedirectResponse('/?oidc_erreur=' + e.message[:200], status_code=303)
        return RedirectResponse(url, status_code=303)

    @api.get('/auth/callback')
    async def auth_callback(request: Request, code: str = '', state: str = '', error: str = ''):
        if error:
            return RedirectResponse('/?oidc_erreur=' + error[:100], status_code=303)
        try:
            qui, role, groupes = await asyncio.to_thread(h.oidc.retour, A.config.access.oidc,
                                                         A.secrets.oidc_client_secret, h.base_publique(request),
                                                         code, state)
        except annuaire.ErreurAcces as e:
            store.audit(e.message[:40], 'auth.refus', '', {'motif': e.message}, methode='oidc', resultat='echec',
                        adresse=h.client(request))
            return RedirectResponse('/?oidc_erreur=' + e.message[:200], status_code=303)
        return h.ouvrir_session({'nom': qui, 'role': role, 'totp': None}, request, 'oidc',
                                reponse=RedirectResponse('/', status_code=303))

    # ================================================================ assistant de premier démarrage (API commune)
    def etapes() -> list[str]:
        e = ['restore', 'account', 'totp', 'machine', 'access', 'backup', 'done']     # restore, backup : admin_appbackup
        return (['code'] if A.config.admin.password_hash is None else []) + e

    @api.get('/api/v1/setup/status')
    async def setup_status():
        c = A.config
        return {'needs_enrollment': c.admin.password_hash is None, 'hostname': c.system.hostname,
                'admin_user': c.admin.username, 'totp_default': True, 'local': True, 'steps': etapes(),
                'version': VERSION}

    @api.post('/api/v1/setup/start')
    async def setup_start(request: Request):
        if A.config.admin.password_hash is not None:
            raise Refus(409, acces.DEJA_FAIT)
        h.limite(request)
        d = await h.corps(request)
        if not acces.code_correct(d.get('code', ''), acces.code_enrolement(A.dossier)):
            await h.echec(request, acces.CODE_FAUX, 403)
        jeton = secrets.token_urlsafe(24)
        store.x("DELETE FROM kv WHERE cle LIKE 'setup:%'")
        store.kv_set(f'setup:{jeton}', {'ts': time.time()})
        return {'session': jeton}

    def etape(jeton: str) -> dict:
        att = store.kv_get(f'setup:{jeton}') if jeton else None
        if not att or time.time() - att['ts'] > 900 or A.config.admin.password_hash is not None:
            raise Refus(400, acces.EXPIRE)
        return att

    def creer_admin(request: Request, nom: str, hash_mdp: str, totp: str | None, mdp: str):
        cfg, sec = A.copie()
        cfg.admin.username = nom
        cfg.admin.password_hash = hash_mdp
        sec.admin_totp = totp
        A.enregistrer(cfg, sec, 'enrolement', 'account.enrol', {'compte': nom, 'totp': bool(totp)})
        store.x("DELETE FROM kv WHERE cle LIKE 'setup:%' OR cle LIKE 'enrolement:%' "
                "OR cle IN ('totp-enrolement', 'mdp-ovf', 'assistant-fini')")
        store.kv_set(acces.ASSISTANT, True)      # étapes Machine, Accès centralisé, Terminé à suivre
        acces.effacer_code(A.dossier)
        acces.demander_mdp_console(A.dossier, mdp)
        c = h.compte(nom)
        return h.ouvrir_session(c, request, extra={'username': nom})

    @api.post('/api/v1/setup/account')
    async def setup_account(request: Request):
        d = await h.corps(request)
        jeton = str(d.get('session', ''))
        att = etape(jeton)
        nom = str(d.get('username', '')).strip()
        if not acces.identifiant_valide(nom) or any(u.username == nom for u in A.config.users):
            raise Refus(400, acces.MSG_IDENTIFIANT)
        mdp = str(d.get('password', ''))
        p = crypto.password_policy(mdp)
        if p:
            raise Refus(400, p)
        if not d.get('totp'):
            return creer_admin(request, nom, crypto.hash_password(mdp), None, mdp)
        sec = crypto.totp_secret()
        uri = crypto.totp_uri(sec, nom, A.config.system.hostname)
        store.kv_set(f'setup:{jeton}', {'ts': att['ts'], 'nom': nom, 'hash': crypto.hash_password(mdp),
                                         'secret': sec, 'mdp': A.coffre.chiffrer(mdp, 'setup')})
        return {'qr_svg': crypto.qr_svg(uri), 'totp_secret': sec, 'otpauth': uri}

    @api.post('/api/v1/setup/totp')
    async def setup_totp(request: Request):
        h.limite(request)
        d = await h.corps(request)
        att = etape(str(d.get('session', '')))
        if not att.get('secret'):
            raise Refus(400, acces.EXPIRE)
        if not crypto.totp_check(att['secret'], str(d.get('code', ''))):
            await h.echec(request, acces.TOTP_FAUX, 400, att['nom'])
        return creer_admin(request, att['nom'], att['hash'], att['secret'], A.coffre.dechiffrer(att['mdp'], 'setup'))

    @api.post('/api/v1/setup/finish')
    async def setup_finish(request: Request):
        s = h.session(request, 'admin')
        store.x('DELETE FROM kv WHERE cle IN (?, ?)', (acces.ASSISTANT, 'assistant-fini'))
        store.audit(s['utilisateur'], 'system.setup_done')
        return {'ok': True}

    # ================================================================ Réglages (propres à kbmc)
    @api.get('/api/v1/settings')
    async def reglages(request: Request):
        h.session(request, 'admin')
        return A.config.options.model_dump(mode='json')

    @api.put('/api/v1/settings')
    async def reglages_poser(request: Request):
        s = h.session(request, 'admin')
        d = await h.corps(request)
        cfg, sec = A.copie()
        cfg.options = cf.Options.model_validate({**cfg.options.model_dump(), **d})
        h.enregistrer(cfg, sec, s, 'settings.set', cfg.options.model_dump(mode='json'))
        return {'ok': True}

    # ================================================================ Système
    @api.get('/api/v1/system')
    async def systeme_lire(request: Request):
        h.session(request)
        c = A.config
        fc, _ = tls_fichiers()
        cert = None
        if os.path.exists(fc):
            cert = crypto.infos_certificat(open(fc).read())
            cert['autosigne'] = cert['sujet'] == cert['emetteur']
        return {'machine': await asyncio.to_thread(systeme.machine, c), 'appliance': True,
                'reglages': {'hostname': c.system.hostname, 'timezone': c.system.timezone, 'ntp': c.system.ntp},
                'reseau': c.network.admin.model_dump(mode='json'),
                'ip_admin': getattr(etat_service, 'ip_admin', None), 'certificat': cert}

    def poser_machine(d: dict, s: dict, action: str):
        cfg, sec = A.copie()
        sysd = cfg.system.model_dump()
        for k in ('hostname', 'timezone', 'ntp'):
            if k in d:
                sysd[k] = d[k]
        cfg.system = cf.System.model_validate(sysd)
        h.enregistrer(cfg, sec, s, action, {k: sysd[k] for k in ('hostname', 'timezone', 'ntp')})

    @api.put('/api/v1/system/host')
    async def systeme_hote(request: Request):
        s = h.session(request, 'admin')
        poser_machine(await h.corps(request), s, 'system.host')
        return {'ok': True}

    @api.put('/api/v1/setup/machine')
    async def setup_machine(request: Request):
        s = h.session(request, 'admin')
        poser_machine(await h.corps(request), s, 'system.host')
        return {'ok': True}

    @api.put('/api/v1/system/network')
    async def systeme_reseau(request: Request):
        s = h.session(request, 'admin')
        d = await h.corps(request)
        cfg, sec = A.copie()
        a = cfg.network.admin.model_dump()
        for k in ('mode', 'address', 'gateway', 'dns', 'search'):
            if k in d:
                a[k] = d[k] or ([] if k in ('dns', 'search') else None)
        cfg.network.admin = cf.AdminNet.model_validate(a)
        h.enregistrer(cfg, sec, s, 'system.network', cfg.network.admin.model_dump(mode='json'))
        return {'ok': True}

    @api.get('/api/v1/system/tls')
    async def tls_lire(request: Request):
        h.session(request)
        fc, _ = tls_fichiers()
        return crypto.infos_certificat(open(fc).read()) if os.path.exists(fc) else {}

    def ecrire_tls(cert: str, cle: str):
        fc, fk = tls_fichiers()
        os.makedirs(os.path.dirname(fc), mode=0o700, exist_ok=True)
        for f, t, m in ((fk, cle, 0o600), (fc, cert, 0o644)):
            tmp = f + '.tmp'
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, m)
            with os.fdopen(fd, 'w') as x:
                x.write(t)
            os.replace(tmp, f)
        banniere()
        demande_root('restart')

    @api.put('/api/v1/system/tls')
    async def tls_importer(request: Request):
        s = h.session(request, 'admin')
        d = await h.corps(request)
        cert, cle = str(d.get('cert', '')), str(d.get('key', ''))
        if '-----BEGIN CERTIFICATE-----' not in cert or 'PRIVATE KEY-----' not in cle or len(cert + cle) > 200000:
            raise Refus(400, 'certificat et clé PEM attendus')
        try:
            crypto.verifier_paire(cert, cle)
            info = crypto.infos_certificat(cert)
        except ValueError as e:
            raise Refus(400, f'certificat : {e}') from None
        ecrire_tls(cert, cle)
        store.audit(s['utilisateur'], 'system.tls_import', info['sujet'], {'empreinte': info['empreinte_sha256']})
        return {'ok': True, 'certificat': info}

    @api.post('/api/v1/system/tls/selfsigned')
    async def tls_autosigne(request: Request):
        s = h.session(request, 'admin')
        nom = A.config.system.hostname
        cert, cle = crypto.certificat_autosigne(nom, getattr(etat_service, 'ip_admin', None), [nom])
        ecrire_tls(cert, cle)
        info = crypto.infos_certificat(cert)
        store.audit(s['utilisateur'], 'system.tls_selfsigned', info['sujet'], {'empreinte': info['empreinte_sha256']})
        return {'ok': True, 'certificat': info}

    @api.post('/api/v1/system/power')
    async def alimentation(request: Request):
        s = h.session(request, 'admin')
        d = await h.corps(request)
        a = d.get('action')
        if a not in ('reboot', 'poweroff'):
            raise Refus(400, 'action inconnue')
        h.reauth(s, d)
        store.audit(s['utilisateur'], f'system.{a}')
        demande_root(a)
        return {'ok': True}

    # ================================================================ Mises à jour
    def resultat_maj():
        f = os.path.join(A.dossier, 'maj', 'resultat.json')
        try:
            return json.load(open(f))
        except (OSError, ValueError):
            return None

    @api.get('/api/v1/updates')
    async def mises_a_jour(request: Request):
        h.session(request)
        u = A.config.updates
        info = store.kv_get('maj-info')
        depose = store.kv_get('maj-depose')
        ova = a_propos().get('ova')
        return {'installee': VERSION, 'ova': ova, 'source': u.source, 'url': u.url,
                'jeton_defini': bool(A.secrets.updates_token), 'derniere': info, 'depose': depose,
                'disponible': bool(info and maj.cle_version(info['version']) > maj.cle_version(VERSION)),
                'resultat': resultat_maj(), 'en_cours': os.path.exists(os.path.join(A.dossier, systeme.DEMANDE)),
                'docker': False}

    @api.put('/api/v1/updates/source')
    async def maj_source(request: Request):
        s = h.session(request, 'admin')
        d = await h.corps(request)
        cfg, sec = A.copie()
        cfg.updates = cf.Updates.model_validate({'source': d.get('source', 'github'), 'url': d.get('url', '') or ''})
        if 'token' in d:
            sec.updates_token = str(d['token'])[:500] or None
        h.enregistrer(cfg, sec, s, 'update.source', {'source': cfg.updates.source, 'url': cfg.updates.url})
        store.kv_set('maj-info', None)
        return {'ok': True}

    @api.post('/api/v1/updates/check')
    async def maj_verifier(request: Request):
        s = h.session(request)
        try:
            info = await asyncio.to_thread(maj.verifier_source, A.config, A.secrets.updates_token)
        except maj.ErreurMaj as e:
            raise Refus(502, str(e)) from None
        info['verifie'] = time.time()
        store.kv_set('maj-info', info)
        store.audit(s['utilisateur'], 'update.check', info['version'])
        return {**info, 'installee': VERSION,
                'disponible': maj.cle_version(info['version']) > maj.cle_version(VERSION)}

    @api.post('/api/v1/updates/upload')
    async def maj_depot(request: Request):
        s = h.session(request, 'admin')
        n = int(request.headers.get('content-length') or 0)
        if n > LIMITE_DEPOT:
            raise Refus(413, 'fichier trop gros')
        chemin = os.path.join(maj_dossier(), 'depot.tar.gz')
        taille = 0
        with open(chemin, 'wb') as f:
            async for bloc in request.stream():
                taille += len(bloc)
                if taille > LIMITE_DEPOT:
                    f.close()
                    os.unlink(chemin)
                    raise Refus(413, 'fichier trop gros')
                f.write(bloc)
        try:
            v = await asyncio.to_thread(maj.controler_archive, chemin)
        except maj.ErreurMaj as e:
            os.unlink(chemin)
            raise Refus(400, str(e)) from None
        final = os.path.join(maj_dossier(), f'kbmc-{v}.tar.gz')
        os.replace(chemin, final)
        info = {'version': v, 'chemin': final, 'sha256': await asyncio.to_thread(maj.sha256, final), 'ts': time.time()}
        store.kv_set('maj-depose', info)
        store.audit(s['utilisateur'], 'update.upload', v, {'sha256': info['sha256']})
        return info

    @api.post('/api/v1/updates/apply')
    async def maj_appliquer(request: Request):
        s = h.session(request, 'admin')
        d = await h.corps(request)
        h.reauth(s, d)
        if A.config.updates.source == 'file':
            info = store.kv_get('maj-depose')
            if not info or not os.path.exists(info['chemin']):
                raise Refus(400, 'source « fichier déposé » : déposer l\'archive kbmc-<version>.tar.gz')
            chemin, sha, v = info['chemin'], info['sha256'], info['version']
        else:
            info = store.kv_get('maj-info')
            if not info:
                raise Refus(400, 'vérifier d\'abord la source')
            try:
                chemin, sha = await asyncio.to_thread(maj.telecharger, info, maj_dossier())
                v = await asyncio.to_thread(maj.controler_archive, chemin)
            except maj.ErreurMaj as e:
                raise Refus(502, str(e)) from None
        if maj.cle_version(v) <= maj.cle_version(VERSION) and not d.get('force'):
            raise Refus(400, f'version {v} déjà installée ou plus ancienne')
        try:
            os.unlink(os.path.join(A.dossier, 'maj', 'resultat.json'))
        except OSError:
            pass
        store.audit(s['utilisateur'], 'update.apply', v, {'sha256': sha})
        demande_root('update', archive=chemin, sha256=sha)
        return {'ok': True, 'version': v, 'sha256': sha}

    # ================================================================ Configuration : export simple et révisions
    @api.get('/api/v1/config/export')
    async def config_export_simple(request: Request):
        s = h.session(request, 'admin')
        cfg, _ = A.copie()
        cfg.meta = cf.Meta(created=time.strftime('%Y-%m-%dT%H:%M:%S%z'), source_host=cfg.system.hostname,
                           kbmc_version=VERSION, generator='kbmc admin')
        store.audit(s['utilisateur'], 'config.export', 'sans secrets')
        return Response(cf.dump_yaml(cfg), media_type='application/yaml',
                        headers={'Content-Disposition':
                                 f'attachment; filename="kbmc-config-{cfg.system.hostname}.yaml"'})

    @api.get('/api/v1/config/revisions')
    async def revisions(request: Request, limite: int = 50):
        h.session(request, 'admin')
        return store.q('SELECT id, ts, auteur, action FROM revisions ORDER BY id DESC LIMIT ?',
                       (max(1, min(limite, 200)),))

    @api.get('/api/v1/config/revisions/{rid}')
    async def revision(rid: int, request: Request):
        h.session(request, 'admin')
        r = store.q('SELECT * FROM revisions WHERE id=?', (rid,))
        if not r:
            raise Refus(404, 'révision inconnue')
        cfg = cf.validate(json.loads(r[0]['config']))
        return Response(cf.dump_yaml(cfg), media_type='application/yaml',
                        headers={'Content-Disposition': f'attachment; filename="kbmc-config-revision-{rid}.yaml"'})

    # ================================================================ Alertes
    @api.get('/api/v1/alerts')
    async def alertes_lire(request: Request):
        h.session(request, 'admin')
        return {'config': sans_secret(A.config.alerts), 'secret_defini': bool(A.secrets.smtp_password),
                'fournisseurs': {k: {'host': v[0], 'port': v[1], 'security': v[2]}
                                 for k, v in alertes.FOURNISSEURS.items()},
                'problemes': alertes.problemes(etat_service, A.cache.occupation()),
                'dernier_envoi': store.kv_get('alertes-dernier')}

    @api.put('/api/v1/alerts')
    async def alertes_poser(request: Request):
        s = h.session(request, 'admin')
        d = await h.corps(request)
        mdp = d.pop('password', None)
        cfg, sec = A.copie()
        cfg.alerts = cf.Alerts.model_validate({**cfg.alerts.model_dump(), **d})
        if mdp:
            sec.smtp_password = str(mdp)[:500]
        h.enregistrer(cfg, sec, s, 'alerts.set', {'actif': cfg.alerts.enabled, 'fournisseur': cfg.alerts.provider})
        return {'ok': True}

    @api.put('/api/v1/alerts/secret')
    async def alertes_secret(request: Request):
        s = h.session(request, 'admin')
        d = await h.corps(request)
        cfg, sec = A.copie()
        sec.smtp_password = str(d.get('password', ''))[:500] or None
        h.enregistrer(cfg, sec, s, 'alerts.secret')
        return {'ok': True}

    @api.post('/api/v1/alerts/test')
    async def alertes_essai(request: Request):
        s = h.session(request, 'admin')
        d = await h.corps(request)
        dest = [str(x) for x in d.get('recipients') or []][:20] or None
        texte = ('Message d\'essai de kbmc ({0}).\nTest message from kbmc ({0}).\n').format(A.config.system.hostname)
        try:
            await asyncio.to_thread(alertes.envoyer, A.config.alerts, A.secrets.smtp_password,
                                    f'[kbmc {A.config.system.hostname}] Essai / Test', texte, dest)
        except alertes.ErreurEnvoi as e:
            store.audit(s['utilisateur'], 'alerts.test', '', {'erreur': str(e)}, resultat='echec')
            raise Refus(502, str(e)) from None
        store.audit(s['utilisateur'], 'alerts.test')
        return {'ok': True}

    # ================================================================ Journaux
    @api.get('/api/v1/logs/syslog')
    async def syslog_lire(request: Request):
        h.session(request, 'admin')
        sl = syslog()
        return {'config': sans_secret(A.config.syslog), 'derniere_erreur': sl.derniere_erreur if sl else None}

    @api.put('/api/v1/logs/syslog')
    async def syslog_poser(request: Request):
        s = h.session(request, 'admin')
        d = await h.corps(request)
        cfg, sec = A.copie()
        cfg.syslog = cf.Syslog.model_validate({**cfg.syslog.model_dump(), **d})
        h.enregistrer(cfg, sec, s, 'logs.syslog', {'actif': cfg.syslog.enabled, 'serveur': cfg.syslog.host,
                                                   'protocole': cfg.syslog.protocol})
        return {'ok': True}

    @api.post('/api/v1/logs/syslog/test')
    async def syslog_essai(request: Request):
        s = h.session(request, 'admin')
        sl = syslog()
        if sl is None:
            raise Refus(503, 'syslog : service indisponible')
        sl.configurer(A.config.syslog)
        try:
            await asyncio.to_thread(sl.essai)
        except alertes.ErreurEnvoi as e:
            raise Refus(502, str(e)) from None
        store.audit(s['utilisateur'], 'logs.syslog_test', A.config.syslog.host)
        return {'ok': True}

    @api.get('/api/v1/logs/bundle')
    async def paquet_support(request: Request):
        s = h.session(request, 'admin')
        donnees = await asyncio.to_thread(paquet)
        store.audit(s['utilisateur'], 'logs.bundle')
        nom = f'kbmc-support-{A.config.system.hostname}-{time.strftime("%Y%m%d-%H%M%S")}.tar.gz'
        return Response(donnees, media_type='application/gzip',
                        headers={'Content-Disposition': f'attachment; filename="{nom}"'})

    def paquet() -> bytes:
        """Version, machine, configuration sans secrets, journal du service, audit, requêtes non implémentées."""
        cfg, _ = A.copie()
        fichiers = {
            'version.txt': f'kbmc {VERSION}\n{json.dumps(a_propos(), ensure_ascii=False)}\n',
            'machine.json': json.dumps(systeme.machine(cfg), ensure_ascii=False, indent=1),
            'config-sans-secrets.yaml': cf.dump_yaml(cfg),
            'service.log': '\n'.join(tampon().lignes) + '\n' if tampon() else '',
            'erreurs.json': json.dumps(getattr(etat_service, 'erreurs', []), ensure_ascii=False, indent=1),
            'audit.json': json.dumps(store.q('SELECT * FROM audit ORDER BY id DESC LIMIT 2000'), ensure_ascii=False),
            'audit-verification.json': json.dumps(store.verifier_audit()),
            'requetes-non-implementees.json': json.dumps(store.q(
                'SELECT bmc, proto, methode, chemin, outil, COUNT(*) AS n FROM requetes WHERE implemente=0 '
                'GROUP BY bmc, proto, methode, chemin, outil ORDER BY n DESC LIMIT 500'), ensure_ascii=False),
        }
        tampon_io = io.BytesIO()
        with tarfile.open(fileobj=tampon_io, mode='w:gz') as t:
            for n, contenu in fichiers.items():
                b = contenu.encode()
                ti = tarfile.TarInfo(f'kbmc-support/{n}')
                ti.size, ti.mtime, ti.mode = len(b), int(time.time()), 0o644
                t.addfile(ti, io.BytesIO(b))
        return tampon_io.getvalue()
