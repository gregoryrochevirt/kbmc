"""Fichier de configuration de kbmc (format « kbmc-config », version 1).

Un seul document (YAML, ou JSON qui en est un sous-ensemble) décrit une appliance kbmc entière : système (nom,
fuseau, NTP), réseau (carte d'administration, carte hors bande des BMC), compte administrateur de l'appliance (hash
scrypt), hyperviseurs déclarés (vCenter, périmètre autorisé, datastore des médias) et chaque BMC simulée (solution,
modèle, firmware, licence, VM liée, IP dédiée, certificat, comptes, protocoles).

Ce document est aussi l'état désiré de l'appliance : l'interface d'administration et l'API le modifient section par
section ; l'export, l'aperçu des différences et l'application d'un fichier passent par ce module.

Secrets (TOTP de l'administrateur, mots de passe des hyperviseurs, mots de passe des comptes des BMC — en clair pour
IPMI RAKP —, clés privées des certificats des BMC) : jamais en clair dans un fichier. Absents, ou chiffrés ensemble
dans la section « secrets » : AES-256-GCM, clé dérivée de la phrase de passe par scrypt N=2^15 r=8 p=1, sel
16 octets, nonce 12 octets, données associées « kbmc-config-file-1 ».

Le schéma JSON publié (docs/kbmc-config.schema.json) est généré depuis ce module par tools/config-schema.py.
"""
from __future__ import annotations

import base64
import hashlib
import ipaddress
import json
import os
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from . import personas

FORMAT = 'kbmc-config'
VERSION = 1
AAD = b'kbmc-config-file-1'
KDF = 'scrypt-n15-r8-p1'
CIPHER = 'AES-256-GCM'

HOSTNAME = r'^[a-z][a-z0-9-]{0,62}$'
FQDN = r'^[a-z0-9]([a-z0-9-]{0,62})(\.[a-z0-9]([a-z0-9-]{0,62}))*$'
TZ = r'^[A-Za-z]+(?:/[A-Za-z0-9_+-]+){0,2}$'
NTP = r'^[a-z0-9]([a-z0-9.-]{0,250})$'
IFNAME = r'^[a-z][a-z0-9.]{1,14}$'
ADMIN = r'^[a-z][a-z0-9_-]{2,31}$'
IDENT = r'^[a-z][a-z0-9-]{0,30}$'
SCRYPT_HASH = r'^scrypt\$15\$8\$1\$[A-Za-z0-9+/]{22}==\$[A-Za-z0-9+/]{43}=$'
BMC_USER = r'^[A-Za-z0-9_.-]{1,39}$'                 # iLO : 39 ; iDRAC, XCC, IMM2 : 16 (règle par solution)
THUMB = r'^([0-9A-F]{2}:){31}[0-9A-F]{2}$'
SERVICE_TAG = r'^[0-9A-Z]{7,10}$'                     # Service Tag Dell (7), série HPE (10), Lenovo (7-8)
FW = r'^[0-9]{1,2}\.[0-9]{2}(\.[0-9]{2}){0,2}$'           # format précis : règle par solution (personas)
B64 = r'^[A-Za-z0-9+/]+={0,2}$'
PEM_CERT = r'^-----BEGIN CERTIFICATE-----\n[A-Za-z0-9+/=\n]+-----END CERTIFICATE-----\n?$'
VM_NAME = r'^[A-Za-z0-9 _.()-]{1,80}$'
MOID = r'^vm-[0-9]{1,10}$'

SECTIONS = ('system', 'network', 'admin', 'access', 'hypervisors', 'bmcs', 'alerts', 'syslog', 'updates', 'options')

# modèles et licences proposés par solution (kbmc/personas)
MODELES = {k: tuple(p.modeles) for k, p in personas.PERSONAS.items()}
LICENCES = {k: tuple(p.licences) for k, p in personas.PERSONAS.items()}
Solution = Literal['idrac8', 'idrac9', 'idrac10', 'ilo5', 'ilo6', 'ilo7', 'xcc', 'xcc2', 'imm2']
Licence = Literal['basic', 'express', 'enterprise', 'datacenter', 'standard', 'advanced', 'advanced-premium',
                  'platinum']
ROLES = ('Administrator', 'Operator', 'ReadOnly', 'None')


class ConfigError(ValueError):
    pass


class M(BaseModel):
    model_config = ConfigDict(extra='forbid')


def _ipv4_iface(v: str) -> str:
    try:
        i = ipaddress.ip_interface(v)
    except ValueError:
        raise ValueError('adresse IPv4 avec préfixe attendue (ex. 192.0.2.20/24)') from None
    if i.version != 4 or '/' not in v:
        raise ValueError('adresse IPv4 avec préfixe attendue (ex. 192.0.2.20/24)')
    return str(i)


def _ipv4(v: str) -> str:
    try:
        a = ipaddress.ip_address(v)
    except ValueError:
        raise ValueError('adresse IPv4 attendue') from None
    if a.version != 4:
        raise ValueError('adresse IPv4 attendue')
    return str(a)


# --------------------------------------------------------------------------------------------- système, réseau
class System(M):
    hostname: str = Field(default='kbmc', pattern=HOSTNAME)
    timezone: str = Field(default='Europe/Paris', pattern=TZ)
    ntp: list[str] = Field(default_factory=list, max_length=8)
    language: Literal['fr', 'en'] = 'fr'                 # langue par défaut de l'interface (choix du navigateur sinon)

    @field_validator('ntp')
    @classmethod
    def _n(cls, v):
        for s in v:
            if not re.fullmatch(NTP, s):
                raise ValueError(f'serveur NTP {s} invalide')
        return v


class AdminNet(M):
    interface: str | None = Field(default=None, pattern=IFNAME)     # vide : première carte en*
    mode: Literal['dhcp', 'static'] = 'dhcp'
    address: str | None = None
    gateway: str | None = None
    dns: list[str] = Field(default_factory=list, max_length=4)
    search: list[str] = Field(default_factory=list, max_length=6)

    @field_validator('address')
    @classmethod
    def _a(cls, v):
        return None if v is None else _ipv4_iface(v)

    @field_validator('gateway')
    @classmethod
    def _g(cls, v):
        return None if v is None else _ipv4(v)

    @field_validator('dns')
    @classmethod
    def _d(cls, v):
        return [_ipv4(x) for x in v]

    @model_validator(mode='after')
    def _m(self):
        if self.mode == 'static' and not self.address:
            raise ValueError('réseau d\'administration statique : adresse requise')
        if self.mode == 'dhcp' and (self.address or self.gateway):
            raise ValueError('réseau d\'administration en DHCP : adresse et passerelle à laisser vides')
        return self


class OobNet(M):
    """Réseau hors bande des BMC : alias IP sur une carte (la carte d'administration par défaut)."""
    interface: str | None = Field(default=None, pattern=IFNAME)     # vide : même carte que l'administration
    vlan: int | None = Field(default=None, ge=1, le=4094)            # sous-interface 802.1Q (carte en trunk)


class Network(M):
    admin: AdminNet = Field(default_factory=AdminNet)
    oob: OobNet = Field(default_factory=OobNet)


class Admin(M):
    username: str = Field(default='kbmc-admin', pattern=ADMIN)
    password_hash: str | None = Field(default=None, pattern=SCRYPT_HASH)


# --------------------------------------------------------------------------------------------- hyperviseurs
ROLES_ADMIN = ('reader', 'operator', 'admin')       # chaque niveau inclut le précédent (règle commune des applis)


class LocalUser(M):
    """Compte local supplémentaire de l'interface d'administration (le compte principal est toujours administrateur).
    Rôles : reader (Lecture), operator (Opérateur : BMC simulées et médias), admin (Administrateur)."""
    username: str = Field(pattern=ADMIN)
    role: Literal['admin', 'operator', 'reader'] = 'reader'
    password_hash: str | None = Field(default=None, pattern=SCRYPT_HASH)

    @field_validator('role', mode='before')
    @classmethod
    def _r(cls, v):
        return 'reader' if v == 'viewer' else v              # nom des versions 0.1 et 0.2


# --------------------------------------------------------------------------------------------- accès centralisé
GROUPE = r'^[^\x00-\x1f]{1,256}$'
URL_HTTP = r'^https?://[^\s/]+[^\s]*$'
LDAP_URL = r'^ldaps?://[A-Za-z0-9.\-\[\]:]+(:[0-9]{1,5})?$'


def _groupes(v: list[str]) -> list[str]:
    for g in v:
        if not re.fullmatch(GROUPE, g):
            raise ValueError(f'nom de groupe invalide : {g}')
    return v


class Oidc(M):
    """Keycloak (OIDC) : flux « authorization code » + PKCE ; le secret du client est dans les secrets chiffrés."""
    enabled: bool = False
    issuer: str = Field(default='', max_length=500)              # https://keycloak.exemple/realms/<realm>
    client_id: str = Field(default='kbmc', min_length=1, max_length=200)
    scopes: str = Field(default='openid profile email', max_length=500)
    groups_claim: str = Field(default='groups', min_length=1, max_length=100)
    username_claim: str = Field(default='preferred_username', min_length=1, max_length=100)
    public_url: str = Field(default='', max_length=500)          # adresse publique (retour /auth/callback)
    groups_admin: list[str] = Field(default_factory=lambda: ['dl-kbmc-fc'], max_length=50)
    groups_operator: list[str] = Field(default_factory=lambda: ['dl-kbmc-rw'], max_length=50)
    groups_reader: list[str] = Field(default_factory=lambda: ['dl-kbmc-ro'], max_length=50)

    _g = field_validator('groups_admin', 'groups_operator', 'groups_reader')(classmethod(lambda cls, v: _groupes(v)))

    @model_validator(mode='after')
    def _m(self):
        for n in ('issuer', 'public_url'):
            if getattr(self, n) and not re.fullmatch(URL_HTTP, getattr(self, n)):
                raise ValueError(f'Keycloak : {n} : URL http(s) attendue')
        if self.enabled and not self.issuer:
            raise ValueError('Keycloak : émetteur (issuer) obligatoire pour l\'activer')
        return self


class ActiveDirectory(M):
    """Active Directory en LDAPS (ou StartTLS) : compte de liaison pour chercher l'utilisateur, liaison avec son mot
    de passe, groupes imbriqués ; mot de passe de liaison dans les secrets chiffrés."""
    enabled: bool = False
    servers: list[str] = Field(default_factory=list, max_length=10)      # ldaps://dc01.exemple.lan:636
    starttls: bool = False
    verify_tls: bool = True
    ca_pem: str = Field(default='', max_length=20000)
    base_dn: str = Field(default='', max_length=500)
    bind_user: str = Field(default='', max_length=500)
    user_attribute: Literal['sAMAccountName', 'userPrincipalName', 'uid', 'mail'] = 'sAMAccountName'
    groups_admin: list[str] = Field(default_factory=lambda: ['dl-kbmc-fc'], max_length=50)
    groups_operator: list[str] = Field(default_factory=lambda: ['dl-kbmc-rw'], max_length=50)
    groups_reader: list[str] = Field(default_factory=lambda: ['dl-kbmc-ro'], max_length=50)

    _g = field_validator('groups_admin', 'groups_operator', 'groups_reader')(classmethod(lambda cls, v: _groupes(v)))

    @field_validator('servers')
    @classmethod
    def _s(cls, v):
        for u in v:
            if not re.fullmatch(LDAP_URL, u):
                raise ValueError(f'serveur LDAP invalide : {u} (ldaps://dc01.exemple.lan:636)')
        return v

    @model_validator(mode='after')
    def _m(self):
        if self.ca_pem and '-----BEGIN CERTIFICATE-----' not in self.ca_pem:
            raise ValueError('Active Directory : certificat de l\'autorité PEM attendu')
        if self.enabled and not (self.servers and self.base_dn and self.bind_user):
            raise ValueError('Active Directory : serveur, base de recherche et compte de liaison obligatoires')
        return self


class Access(M):
    oidc: Oidc = Field(default_factory=Oidc)
    ad: ActiveDirectory = Field(default_factory=ActiveDirectory)


# --------------------------------------------------------------------------------------------- alertes, journaux, MAJ
COURRIEL = r'^[^@\s]{1,64}@[^@\s]{1,255}$'


class Alerts(M):
    """Alertes par e-mail (SMTP avec mot de passe ; mot de passe dans les secrets chiffrés)."""
    enabled: bool = False
    provider: Literal['relay', 'gmail', 'm365', 'outlook'] = 'relay'
    host: str = Field(default='', max_length=253)
    port: int = Field(default=587, ge=1, le=65535)
    security: Literal['starttls', 'tls', 'none'] = 'starttls'
    username: str = Field(default='', max_length=320)
    sender: str = Field(default='', max_length=320)
    recipients: list[str] = Field(default_factory=list, max_length=20)
    report: Literal['off', 'daily', 'weekly'] = 'off'
    report_hour: int = Field(default=7, ge=0, le=23)

    @field_validator('recipients')
    @classmethod
    def _r(cls, v):
        for a in v:
            if not re.fullmatch(COURRIEL, a):
                raise ValueError(f'adresse e-mail invalide : {a}')
        return v

    @model_validator(mode='after')
    def _m(self):
        if self.sender and not re.fullmatch(COURRIEL, self.sender):
            raise ValueError(f'adresse e-mail invalide : {self.sender}')
        if self.enabled and not (self.host and self.sender and self.recipients):
            raise ValueError('alertes : serveur, expéditeur et destinataires obligatoires')
        return self


class Syslog(M):
    """Envoi des journaux du service et de l'audit à un serveur syslog distant (RFC 5424)."""
    enabled: bool = False
    host: str = Field(default='', max_length=253)
    port: int = Field(default=514, ge=1, le=65535)
    protocol: Literal['udp', 'tcp', 'tls'] = 'udp'
    ca_pem: str = Field(default='', max_length=20000)

    @model_validator(mode='after')
    def _m(self):
        if self.host and not re.fullmatch(r'^[A-Za-z0-9.:-]{1,253}$', self.host):
            raise ValueError(f'serveur syslog invalide : {self.host}')
        if self.enabled and not self.host:
            raise ValueError('syslog : serveur obligatoire')
        return self


class Updates(M):
    """Source des mises à jour du code de kbmc (archive kbmc-<version>.tar.gz et SHA256SUMS d'une release)."""
    source: Literal['github', 'gitlab', 'http', 'file'] = 'github'
    url: str = Field(default='', max_length=500)     # gitlab : https://<gitlab>/api/v4/projects/<id> ; http : dossier

    @model_validator(mode='after')
    def _m(self):
        if self.url and not re.fullmatch(URL_HTTP, self.url):
            raise ValueError('mises à jour : URL http(s) attendue')
        if self.source in ('gitlab', 'http') and not self.url:
            raise ValueError('mises à jour : URL obligatoire pour cette source')
        return self


class Scope(M):
    """Périmètre autorisé : kbmc refuse toute VM qui n'y est pas."""
    name_prefix: str = Field(default='', max_length=64)
    hosts: list[str] = Field(default_factory=list, max_length=64)
    datacenters: list[str] = Field(default_factory=list, max_length=64)

    @field_validator('hosts', 'datacenters')
    @classmethod
    def _h(cls, v):
        for x in v:
            if not re.fullmatch(r'^[A-Za-z0-9 _.()-]{1,253}$', x):
                raise ValueError(f'{x} invalide')
        return v


class Hypervisor(M):
    id: str = Field(pattern=IDENT)
    type: Literal['vsphere'] = 'vsphere'
    address: str = Field(pattern=FQDN.replace('[a-z0-9]', '[A-Za-z0-9]'))
    port: int = Field(default=443, ge=1, le=65535)
    username: str = Field(min_length=1, max_length=255)
    thumbprint: str = Field(pattern=THUMB)                   # SHA-256 du certificat, épinglé
    scope: Scope = Field(default_factory=Scope)
    media_datastore: str = Field(min_length=1, max_length=253)    # datastore du cache de médias
    media_folder: str = Field(default='kbmc-media', pattern=r'^[A-Za-z0-9_.-]{1,64}$')


# --------------------------------------------------------------------------------------------- BMC simulées
class BmcAccount(M):
    slot: int = Field(ge=1, le=16)                           # iDRAC : 2 à 16 (le 1 est réservé) ; iLO, XCC : 1 à 12
    username: str = Field(pattern=BMC_USER)
    role: Literal['Administrator', 'Operator', 'ReadOnly', 'None'] = 'Administrator'
    enabled: bool = True
    ipmi: bool = True                                        # privilège IPMI sur le LAN aligné sur le rôle


class BmcNetwork(M):
    address: str                                             # IP dédiée de la BMC, avec préfixe
    gateway: str | None = None
    hostname: str = Field(pattern=HOSTNAME)                  # nom DNS de la BMC (iDRAC.NIC.DNSRacName)

    @field_validator('address')
    @classmethod
    def _a(cls, v):
        return _ipv4_iface(v)

    @field_validator('gateway')
    @classmethod
    def _g(cls, v):
        return None if v is None else _ipv4(v)


class BmcCertificate(M):
    mode: Literal['self-signed', 'imported'] = 'self-signed'
    pem: str | None = Field(default=None, pattern=PEM_CERT, max_length=20000)   # certificat public (sans la clé)


class BmcServices(M):
    https: bool = True
    redfish: bool = True
    ssh: bool = True
    ipmi_lan: bool = True
    # ports d'écoute (443 / 22 / 623 sur l'IP dédiée) ; autre valeur : essais de développement seulement
    https_port: int = Field(default=443, ge=1, le=65535)
    ssh_port: int = Field(default=22, ge=1, le=65535)
    ipmi_port: int = Field(default=623, ge=1, le=65535)


class BmcVm(M):
    hypervisor: str = Field(pattern=IDENT)
    name: str = Field(pattern=VM_NAME)
    moid: str | None = Field(default=None, pattern=MOID)


class Bmc(M):
    id: str = Field(pattern=IDENT)
    solution: Solution = 'idrac9'
    model: str = 'PowerEdge R650'
    firmware: str = Field(default='7.10.70.00', pattern=FW)
    bios_version: str = Field(default='1.14.1', pattern=r'^[A-Z0-9 v.]{3,16}$')
    license: Licence = 'enterprise'
    service_tag: str = Field(pattern=SERVICE_TAG)            # numéro de série du serveur (Service Tag chez Dell)
    vm: BmcVm
    network: BmcNetwork
    certificate: BmcCertificate = Field(default_factory=BmcCertificate)
    accounts: list[BmcAccount] = Field(min_length=1, max_length=15)
    services: BmcServices = Field(default_factory=BmcServices)
    sol_port: int | None = Field(default=None, ge=1024, le=65535)   # port série réseau de la VM sur l'hôte ESXi

    @model_validator(mode='after')
    def _c(self):
        p = personas.get(self.solution)
        if self.model not in p.modeles:
            raise ValueError(f'modèle {self.model} non proposé pour {self.solution} '
                             f'({", ".join(p.modeles)})')
        if self.license not in p.licences:
            raise ValueError(f'licence {self.license} non proposée pour {self.solution} ({", ".join(p.licences)})')
        if not re.fullmatch(p.fw_motif, self.firmware):
            raise ValueError(f'version de firmware {self.firmware} invalide pour {p.nom} (exemple : {p.fw_defaut})')
        if len(self.service_tag) != p.serie_long:
            raise ValueError(f'numéro de série : {p.serie_long} caractères pour {p.nom}')
        for a in self.accounts:
            if not p.slots[0] <= a.slot <= p.slots[1]:
                raise ValueError(f'emplacement de compte {a.slot} hors de {p.slots[0]}-{p.slots[1]} pour {p.nom}')
            if len(a.username) > p.user_max:
                raise ValueError(f'nom de compte {a.username} : {p.user_max} caractères au plus pour {p.nom}')
        slots = [a.slot for a in self.accounts]
        if len(set(slots)) != len(slots):
            raise ValueError('emplacement de compte en double')
        noms = [a.username for a in self.accounts]
        if len(set(noms)) != len(noms):
            raise ValueError('nom de compte en double')
        if not any(a.enabled and a.role == 'Administrator' for a in self.accounts):
            raise ValueError('au moins un compte Administrator actif requis')
        if self.network.gateway and ipaddress.ip_address(self.network.gateway) not in \
                ipaddress.ip_interface(self.network.address).network:
            raise ValueError('passerelle hors du réseau de la BMC')
        if self.certificate.mode == 'imported' and not self.certificate.pem:
            raise ValueError('certificat importé : pem requis')
        return self


class Options(M):
    unimplemented_log: bool = True            # journal des requêtes non implémentées
    request_log_days: int = Field(default=14, ge=1, le=365)


class Meta(M):
    created: str | None = Field(default=None, max_length=40)
    source_host: str | None = Field(default=None, max_length=64)
    kbmc_version: str | None = Field(default=None, max_length=40)
    generator: str | None = Field(default=None, max_length=80)
    comment: str | None = Field(default=None, max_length=500)


# --------------------------------------------------------------------------------------------- secrets
class EncryptedSecrets(M):
    kdf: Literal['scrypt-n15-r8-p1'] = KDF
    cipher: Literal['AES-256-GCM'] = CIPHER
    salt: str = Field(pattern=B64, min_length=24, max_length=24)
    nonce: str = Field(pattern=B64, min_length=16, max_length=16)
    ct: str = Field(pattern=B64, min_length=24, max_length=4_000_000)


class Secrets(M):
    """Contenu déchiffré de la section « secrets » (jamais écrit en clair dans un fichier)."""
    admin_totp: str | None = Field(default=None, pattern=r'^[A-Z2-7]{16,64}$')
    users_totp: dict[str, str] = Field(default_factory=dict)                 # compte local → secret TOTP
    hypervisor_passwords: dict[str, str] = Field(default_factory=dict)
    bmc_passwords: dict[str, dict[str, str]] = Field(default_factory=dict)   # bmc → compte → mot de passe
    bmc_keys: dict[str, str] = Field(default_factory=dict)                   # bmc → clé privée PEM
    oidc_client_secret: str | None = Field(default=None, max_length=500)
    ad_bind_password: str | None = Field(default=None, max_length=500)
    smtp_password: str | None = Field(default=None, max_length=500)
    updates_token: str | None = Field(default=None, max_length=500)          # jeton GitLab (lecture des releases)

    @field_validator('hypervisor_passwords')
    @classmethod
    def _hp(cls, v):
        for k, s in v.items():
            if not re.fullmatch(IDENT, k) or not 1 <= len(s) <= 256:
                raise ValueError(f'mot de passe de l\'hyperviseur {k} invalide')
        return v

    @field_validator('bmc_passwords')
    @classmethod
    def _bp(cls, v):
        for b, comptes in v.items():
            if not re.fullmatch(IDENT, b):
                raise ValueError(f'BMC {b} invalide')
            for u, s in comptes.items():
                if not re.fullmatch(BMC_USER, u):
                    raise ValueError(f'compte {u} invalide')
                verifier_mdp_bmc(s, f'{b}/{u}')
        return v

    @field_validator('users_totp')
    @classmethod
    def _ut(cls, v):
        for u, t in v.items():
            if not re.fullmatch(ADMIN, u) or not re.fullmatch(r'[A-Z2-7]{16,64}', t):
                raise ValueError(f'secret TOTP du compte {u} invalide')
        return v

    @field_validator('bmc_keys')
    @classmethod
    def _bk(cls, v):
        for b, k in v.items():
            if not re.fullmatch(IDENT, b) or '-----BEGIN' not in k or 'PRIVATE KEY-----' not in k:
                raise ValueError(f'clé privée de {b} invalide')
        return v


def verifier_mdp_bmc(s: str, quoi: str = 'mot de passe') -> str:
    """Règle iDRAC 9 : 1 à 20 caractères imprimables (limite IPMI 2.0 : 20 octets)."""
    if not (1 <= len(s) <= 20 and re.fullmatch(r'[\x21-\x7e]+', s)):
        raise ValueError(f'{quoi} : 1 à 20 caractères ASCII imprimables, sans espace')
    return s


class KbmcConfig(M):
    """Document complet du fichier de configuration (et état désiré de l'appliance)."""
    format: Literal['kbmc-config'] = FORMAT
    version: Literal[1] = VERSION
    meta: Meta | None = None
    system: System = Field(default_factory=System)
    network: Network = Field(default_factory=Network)
    admin: Admin = Field(default_factory=Admin)
    users: list[LocalUser] = Field(default_factory=list, max_length=32)
    access: Access = Field(default_factory=Access)
    hypervisors: list[Hypervisor] = Field(default_factory=list, max_length=32)
    bmcs: list[Bmc] = Field(default_factory=list, max_length=256)
    alerts: Alerts = Field(default_factory=Alerts)
    syslog: Syslog = Field(default_factory=Syslog)
    updates: Updates = Field(default_factory=Updates)
    options: Options = Field(default_factory=Options)
    secrets: EncryptedSecrets | None = None

    @model_validator(mode='after')
    def _c(self):
        noms = [self.admin.username] + [u.username for u in self.users]
        if len(set(noms)) != len(noms):
            raise ValueError('nom de compte d\'administration en double')
        hyp = [h.id for h in self.hypervisors]
        if len(set(hyp)) != len(hyp):
            raise ValueError('identifiant d\'hyperviseur en double')
        ids, ips, vms, sol = set(), set(), set(), set()
        adm = self.network.admin.address
        adm_ip = adm.split('/')[0] if adm else None
        for b in self.bmcs:
            if b.id in ids:
                raise ValueError(f'BMC {b.id} en double')
            ids.add(b.id)
            ip = b.network.address.split('/')[0]
            if ip in ips:
                raise ValueError(f'IP {ip} attribuée à deux BMC')
            if ip == adm_ip:
                raise ValueError(f'IP {ip} déjà utilisée par l\'administration de l\'appliance')
            ips.add(ip)
            if b.vm.hypervisor not in hyp:
                raise ValueError(f'BMC {b.id} : hyperviseur {b.vm.hypervisor} non déclaré')
            cle = (b.vm.hypervisor, b.vm.name)
            if cle in vms:
                raise ValueError(f'VM {b.vm.name} liée à deux BMC')
            vms.add(cle)
            if b.sol_port:
                if (b.vm.hypervisor, b.sol_port) in sol:
                    raise ValueError(f'port série {b.sol_port} attribué deux fois')
                sol.add((b.vm.hypervisor, b.sol_port))
        return self


# --------------------------------------------------------------------------------------------- lecture / écriture
def _sans_double(paires):
    d = {}
    for k, v in paires:
        if k in d:
            raise ConfigError(f'clé en double : {k}')
        d[k] = v
    return d


def parse_text(text: str) -> dict:
    """YAML (sûr) ou JSON ; clés en double refusées."""
    import yaml
    if len(text) > 8 << 20:
        raise ConfigError('fichier trop gros (8 Mio au plus)')
    t = text.lstrip()
    if t.startswith('{'):
        try:
            d = json.loads(text, object_pairs_hook=_sans_double)
        except ValueError as e:
            raise ConfigError(f'JSON invalide : {e}') from None
    else:
        class Chargeur(yaml.SafeLoader):
            pass

        def mapping(loader, node, deep=False):
            loader.flatten_mapping(node)
            return _sans_double((loader.construct_object(k, deep=deep), loader.construct_object(v, deep=deep))
                                for k, v in node.value)
        Chargeur.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, mapping)
        try:
            d = yaml.load(text, Loader=Chargeur)     # noqa: S506 — chargeur dérivé de SafeLoader
        except yaml.YAMLError as e:
            raise ConfigError(f'YAML invalide : {e}') from None
    if not isinstance(d, dict):
        raise ConfigError('document attendu : un dictionnaire (format, version, sections)')
    return d


def errors_text(e: ValidationError) -> str:
    return '; '.join(f'{".".join(str(x) for x in err["loc"]) or "document"} : {err["msg"]}' for err in e.errors())


def load(text: str) -> KbmcConfig:
    d = parse_text(text)
    if d.get('format') != FORMAT:
        raise ConfigError(f'format « {FORMAT} » attendu')
    if d.get('version') != VERSION:
        raise ConfigError(f'version {VERSION} attendue')
    return validate(d)


def validate(d: dict) -> KbmcConfig:
    try:
        return KbmcConfig.model_validate(d)
    except ValidationError as e:
        raise ConfigError(errors_text(e)) from None


def to_dict(cfg: KbmcConfig) -> dict:
    return cfg.model_dump(mode='json', exclude_none=True)


def dump_yaml(cfg: KbmcConfig | dict) -> str:
    import yaml
    d = to_dict(cfg) if isinstance(cfg, KbmcConfig) else cfg
    entete = ('# Fichier de configuration kbmc (format kbmc-config, version 1).\n'
              '# Schéma : docs/kbmc-config.schema.json du projet kbmc.\n'
              '# Aucun secret en clair : section « secrets » chiffrée par phrase de passe (ou absente).\n')
    return entete + yaml.safe_dump(d, sort_keys=False, allow_unicode=True, default_flow_style=False, width=120)


# --------------------------------------------------------------------------------------------- chiffrement
def _key(passphrase: str, salt: bytes) -> bytes:
    return hashlib.scrypt(passphrase.encode(), salt=salt, n=2 ** 15, r=8, p=1, maxmem=64 << 20, dklen=32)


def encrypt_secrets(sec: Secrets, passphrase: str, salt: bytes | None = None,
                    nonce: bytes | None = None) -> EncryptedSecrets:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    if len(passphrase) < 12:
        raise ConfigError('phrase de passe : 12 caractères minimum')
    salt = salt or os.urandom(16)
    nonce = nonce or os.urandom(12)
    raw = json.dumps(sec.model_dump(mode='json', exclude_none=True), separators=(',', ':')).encode()
    ct = AESGCM(_key(passphrase, salt)).encrypt(nonce, raw, AAD)
    return EncryptedSecrets(salt=base64.b64encode(salt).decode(), nonce=base64.b64encode(nonce).decode(),
                            ct=base64.b64encode(ct).decode())


def decrypt_secrets(enc: EncryptedSecrets | None, passphrase: str | None) -> Secrets:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    if enc is None:
        return Secrets()
    if not passphrase:
        raise ConfigError('ce fichier contient des secrets chiffrés : phrase de passe requise')
    try:
        raw = AESGCM(_key(passphrase, base64.b64decode(enc.salt))).decrypt(base64.b64decode(enc.nonce),
                                                                          base64.b64decode(enc.ct), AAD)
    except Exception:  # noqa: BLE001 — InvalidTag ou base64 altéré
        raise ConfigError('phrase de passe incorrecte ou secrets altérés') from None
    try:
        return Secrets.model_validate(json.loads(raw))
    except (ValidationError, ValueError) as e:
        raise ConfigError(f'secrets : {e}') from None


# --------------------------------------------------------------------------------------------- différences
def diff(avant, apres, chemin: str = '') -> list[dict]:
    """Différences entre deux documents JSON (dictionnaires parcourus, listes d'objets à « id » appariées par id,
    autres listes comparées entières)."""
    out = []
    if isinstance(avant, dict) and isinstance(apres, dict):
        for k in list(avant) + [k for k in apres if k not in avant]:
            p = f'{chemin}.{k}' if chemin else str(k)
            if k not in apres:
                out.append({'path': p, 'before': avant[k], 'after': None})
            elif k not in avant:
                out.append({'path': p, 'before': None, 'after': apres[k]})
            else:
                out += diff(avant[k], apres[k], p)
    elif isinstance(avant, list) and isinstance(apres, list) and all(
            isinstance(x, dict) and 'id' in x for x in avant + apres):
        a, b = {x['id']: x for x in avant}, {x['id']: x for x in apres}
        for k in list(a) + [k for k in b if k not in a]:
            p = f'{chemin}[{k}]'
            if k not in b:
                out.append({'path': p, 'before': a[k], 'after': None})
            elif k not in a:
                out.append({'path': p, 'before': None, 'after': b[k]})
            else:
                out += diff(a[k], b[k], p)
    elif avant != apres:
        out.append({'path': chemin, 'before': avant, 'after': apres})
    return out


def sections_changees(d: list[dict]) -> list[str]:
    return sorted({x['path'].split('.')[0].split('[')[0] for x in d})


# --------------------------------------------------------------------------------------------- schéma JSON
FORMATS = {
    'AdminNet': {'address': 'kbmc-ipv4-iface', 'gateway': 'kbmc-ipv4', 'dns': 'kbmc-ipv4'},
    'BmcNetwork': {'address': 'kbmc-ipv4-iface', 'gateway': 'kbmc-ipv4'},
}


def _branche(s: dict) -> list[dict]:
    if 'anyOf' in s:
        return [b for x in s['anyOf'] if x.get('type') != 'null' for b in _branche(x)]
    if s.get('type') == 'array':
        return _branche(s['items']) if 'items' in s else []
    return [s] if s.get('type') == 'string' else []


def json_schema() -> dict:
    s = KbmcConfig.model_json_schema()
    defs = s.get('$defs', {})
    for nom, champs in FORMATS.items():
        for champ, fmt in champs.items():
            prop = defs.get(nom, {}).get('properties', {}).get(champ)
            assert prop is not None, f'{nom}.{champ} absent du schéma'
            for b in _branche(prop):
                b['format'] = fmt
    defs['System']['properties']['ntp']['items']['pattern'] = NTP
    s['$schema'] = 'https://json-schema.org/draft/2020-12/schema'
    s['$id'] = 'https://github.com/gregoryrochevirt/kbmc/blob/main/docs/kbmc-config.schema.json'
    s['title'] = 'kbmc-config'
    s['description'] = ('Fichier de configuration kbmc (version 1). Règles de champ : motifs et « format » kbmc-* '
                        '(voir kbmc/configfile.py) ; règles de cohérence : kbmc/configfile.py.')
    return s
