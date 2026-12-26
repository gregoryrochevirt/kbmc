"""Accès centralisé à l'administration de l'appliance : Keycloak (OIDC) et Active Directory (LDAPS).

- Keycloak : flux « authorization code » + PKCE, id_token vérifié (signature JWKS, audience, émetteur), rôle déduit
  des groupes du jeton (claim configurable, « groups » par défaut).
- Active Directory : LDAPS (ou StartTLS), compte de liaison pour chercher l'utilisateur, liaison avec son mot de
  passe, groupes imbriqués résolus par LDAP_MATCHING_RULE_IN_CHAIN.
Rôles : admin > operator > reader ; le premier niveau dont un groupe correspond l'emporte. Réglages dans la section
« access » de la configuration, secrets (secret du client, mot de passe de liaison) dans les secrets chiffrés.
"""
from __future__ import annotations

import base64
import hashlib
import json
import secrets
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from . import configfile as cf


class ErreurAcces(Exception):
    def __init__(self, statut: int, message: str):
        super().__init__(message)
        self.statut, self.message = statut, message


def role_des_groupes(groupes: list[str], c) -> str | None:
    """Groupes Keycloak (« /dl-x » ou « dl-x ») ou AD (CN / sAMAccountName) → rôle ; comparaison sans casse."""
    vus = set()
    for g in groupes:
        g = str(g).strip().lower()
        vus.add(g.lstrip('/'))
        vus.add(g.rsplit('/', 1)[-1])
    for role, liste in (('admin', c.groups_admin), ('operator', c.groups_operator), ('reader', c.groups_reader)):
        if any(x.lower().lstrip('/') in vus for x in liste):
            return role
    return None


# --------------------------------------------------------------------------------------------- Keycloak (OIDC)
class Oidc:
    def __init__(self):
        self._meta: dict[str, dict] = {}
        self._etats: dict[str, tuple[float, str]] = {}
        self._verrou = threading.Lock()

    @staticmethod
    def _json(url: str, donnees: dict | None = None) -> tuple[int, dict]:
        corps = urllib.parse.urlencode(donnees).encode() if donnees is not None else None
        req = urllib.request.Request(url, data=corps, headers={'Accept': 'application/json'})
        try:
            with urllib.request.urlopen(req, timeout=15) as r:      # noqa: S310 — URL de l'administrateur
                return r.status, json.load(r)
        except urllib.error.HTTPError as e:
            try:
                return e.code, json.load(e)
            except ValueError:
                return e.code, {}
        except (OSError, ValueError) as e:
            raise ErreurAcces(503, f'Keycloak injoignable : {e}') from None

    def decouverte(self, c: cf.Oidc, forcer: bool = False) -> dict:
        em = c.issuer.rstrip('/')
        m = self._meta.get(em)
        if m and not forcer and time.time() - m['_ts'] < 3600:
            return m
        statut, m = self._json(em + '/.well-known/openid-configuration')
        if statut != 200:
            raise ErreurAcces(503, f'Keycloak injoignable : HTTP {statut}')
        if m.get('issuer', '').rstrip('/') != em:
            raise ErreurAcces(503, f'émetteur annoncé différent : {m.get("issuer")}')
        import jwt
        m['_ts'] = time.time()
        m['_jwks'] = jwt.PyJWKClient(m['jwks_uri'])
        self._meta[em] = m
        return m

    def tester(self, c: cf.Oidc, secret: str | None) -> dict:
        if not c.issuer:
            raise ErreurAcces(400, 'Keycloak : émetteur (issuer) obligatoire pour l\'activer')
        m = self.decouverte(c, forcer=True)
        return {'ok': True, 'emetteur': m['issuer'], 'autorisation': m['authorization_endpoint'],
                'secret_defini': bool(secret)}

    def url(self, c: cf.Oidc, base: str, suivant: str = '/') -> str:
        if not c.enabled or not c.issuer:
            raise ErreurAcces(400, 'Keycloak n\'est pas activé')
        m = self.decouverte(c)
        etat, verif = secrets.token_urlsafe(24), secrets.token_urlsafe(48)
        defi = base64.urlsafe_b64encode(hashlib.sha256(verif.encode()).digest()).decode().rstrip('=')
        with self._verrou:
            t = time.time()
            for k, v in list(self._etats.items()):
                if v[0] < t:
                    self._etats.pop(k, None)
            if len(self._etats) > 1000:
                raise ErreurAcces(429, 'Trop d\'échecs : réessayer dans 5 minutes.')
            self._etats[etat] = (t + 600, verif)
        p = {'response_type': 'code', 'client_id': c.client_id, 'redirect_uri': base + '/auth/callback',
             'scope': c.scopes, 'state': etat, 'code_challenge': defi, 'code_challenge_method': 'S256'}
        return f'{m["authorization_endpoint"]}?{urllib.parse.urlencode(p)}'

    def retour(self, c: cf.Oidc, secret: str | None, base: str, code: str, etat: str) -> tuple[str, str, list[str]]:
        """→ (utilisateur, rôle, groupes)."""
        with self._verrou:
            e = self._etats.pop(etat or '', None)
        if not e or e[0] < time.time():
            raise ErreurAcces(400, 'retour Keycloak invalide ou expiré : recommencer')
        if not secret:
            raise ErreurAcces(503, 'secret du client Keycloak absent')
        m = self.decouverte(c)
        statut, r = self._json(m['token_endpoint'], {
            'grant_type': 'authorization_code', 'code': code, 'redirect_uri': base + '/auth/callback',
            'client_id': c.client_id, 'client_secret': secret, 'code_verifier': e[1]})
        if statut != 200:
            raise ErreurAcces(401, f'échange du code refusé par Keycloak (HTTP {statut})')
        import jwt
        idt = r.get('id_token') or ''
        try:
            cle = m['_jwks'].get_signing_key_from_jwt(idt)
            claims = jwt.decode(idt, cle.key, algorithms=['RS256', 'ES256', 'PS256'], audience=c.client_id,
                                issuer=m['issuer'])
        except jwt.PyJWTError as x:
            raise ErreurAcces(401, f'id_token refusé : {x}') from None
        groupes = claims.get(c.groups_claim) or []
        groupes = [groupes] if isinstance(groupes, str) else [str(g) for g in groupes]
        qui = str(claims.get(c.username_claim) or claims.get('email') or claims['sub'])[:200]
        role = role_des_groupes(groupes, c)
        if not role:
            raise ErreurAcces(403, 'aucun groupe autorisé pour kbmc : {0}'.format(
                ', '.join(c.groups_admin + c.groups_operator + c.groups_reader)))
        return qui, role, groupes

    def fin_session(self, c: cf.Oidc, base: str) -> str:
        if not c.enabled or not c.issuer:
            return base + '/'
        try:
            fin = self.decouverte(c).get('end_session_endpoint')
        except ErreurAcces:
            return base + '/'
        if not fin:
            return base + '/'
        return f'{fin}?{urllib.parse.urlencode({"client_id": c.client_id, "post_logout_redirect_uri": base + "/"})}'


# --------------------------------------------------------------------------------------------- Active Directory
def _ad_pool(c: cf.ActiveDirectory):
    from ldap3 import FIRST, Server, ServerPool, Tls
    tls = Tls(validate=ssl.CERT_REQUIRED, ca_certs_data=c.ca_pem or None) if c.verify_tls \
        else Tls(validate=ssl.CERT_NONE)
    return ServerPool([Server(u, use_ssl=u.startswith('ldaps://'), tls=tls, connect_timeout=5) for u in c.servers],
                      FIRST, active=1, exhaust=60)


def _ad_lier(c: cf.ActiveDirectory, pool, qui: str, mdp: str):
    from ldap3 import AUTO_BIND_NO_TLS, AUTO_BIND_TLS_BEFORE_BIND, Connection
    from ldap3.core.exceptions import LDAPBindError, LDAPException
    try:
        return Connection(pool, user=qui, password=mdp, auto_bind=AUTO_BIND_TLS_BEFORE_BIND if c.starttls
                          else AUTO_BIND_NO_TLS, receive_timeout=10, read_only=True)
    except LDAPBindError:
        return None
    except LDAPException as e:
        raise ErreurAcces(503, f'annuaire injoignable : {e}') from None


def ad_authentifier(c: cf.ActiveDirectory, liaison: str | None, utilisateur: str, mdp: str) -> tuple[str, list[str]]:
    """→ (identifiant sAMAccountName en minuscules, groupes). Refus : ErreurAcces 401."""
    from ldap3 import SUBTREE
    from ldap3.utils.conv import escape_filter_chars
    if not mdp:
        raise ErreurAcces(401, 'Identifiant, mot de passe ou code refusé.')   # liaison anonyme sinon « réussie »
    if not liaison:
        raise ErreurAcces(503, 'mot de passe du compte de liaison AD absent')
    pool = _ad_pool(c)
    svc = _ad_lier(c, pool, c.bind_user, liaison)
    if svc is None:
        raise ErreurAcces(503, 'compte de liaison AD refusé par l\'annuaire')
    try:
        nom = utilisateur.split('\\', 1)[-1]
        attr = 'userPrincipalName' if '@' in nom and c.user_attribute == 'sAMAccountName' else c.user_attribute
        filtre = (f'(&(objectClass=user)(objectCategory=person)({attr}={escape_filter_chars(nom)})'
                  '(!(userAccountControl:1.2.840.113556.1.4.803:=2)))')
        svc.search(c.base_dn, filtre, SUBTREE, attributes=['sAMAccountName'], size_limit=2)
        trouves = [e for e in svc.entries if e.entry_dn]
        if len(trouves) != 1:
            raise ErreurAcces(401, 'Identifiant, mot de passe ou code refusé.')
        dn = trouves[0].entry_dn
        sam = (trouves[0].entry_attributes_as_dict.get('sAMAccountName') or [nom])[0]
        moi = _ad_lier(c, pool, dn, mdp)
        if moi is None:
            raise ErreurAcces(401, 'Identifiant, mot de passe ou code refusé.')
        moi.unbind()
        svc.search(c.base_dn, f'(&(objectClass=group)(member:1.2.840.113556.1.4.1941:={escape_filter_chars(dn)}))',
                   SUBTREE, attributes=['cn', 'sAMAccountName'])
        groupes = set()
        for e in svc.entries:
            for a in ('cn', 'sAMAccountName'):
                for v in e.entry_attributes_as_dict.get(a) or []:
                    groupes.add(str(v))
        return str(sam).lower(), sorted(groupes)
    finally:
        svc.unbind()


def ad_tester(c: cf.ActiveDirectory, liaison: str | None, utilisateur: str = '', mdp: str = '') -> dict:
    if not (c.servers and c.base_dn and c.bind_user):
        raise ErreurAcces(400, 'Active Directory : serveur, base de recherche et compte de liaison obligatoires')
    if not liaison:
        raise ErreurAcces(400, 'mot de passe du compte de liaison AD absent')
    t0 = time.time()
    pool = _ad_pool(c)
    svc = _ad_lier(c, pool, c.bind_user, liaison)
    if svc is None:
        raise ErreurAcces(400, 'compte de liaison AD refusé par l\'annuaire')
    serveur = str(svc.server.host) if svc.server else None
    svc.unbind()
    r = {'ok': True, 'serveur': serveur, 'ms': round((time.time() - t0) * 1000)}
    if utilisateur:
        nom, groupes = ad_authentifier(c, liaison, utilisateur, mdp)
        r.update({'utilisateur': nom, 'groupes': groupes, 'role': role_des_groupes(groupes, c)})
    return r
