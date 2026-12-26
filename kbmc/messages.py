"""Traduction des messages de l'appliance (erreurs de l'API d'administration, états du média virtuel).

Les messages sont rédigés en français dans le code ; ce catalogue donne leur version anglaise. Les parties
variables sont notées {0}, {1}… et retraduites elles-mêmes (message imbriqué : « certificat : <erreur> »).
Les messages produits par pydantic (validation du fichier de configuration) sont en anglais : ils ont ici leur
version française. Les réponses Redfish, racadm et IPMI ne passent pas par ce module : elles restent en anglais,
comme sur le matériel, sauf les erreurs internes de l'appliance qu'elles relaient (traduites en anglais).
"""
from __future__ import annotations

import re

# français → anglais
FR_EN: list[tuple[str, str]] = [
    ('Value error, {0}', '{0}'),                 # préfixe ajouté par pydantic aux erreurs des validateurs
    # accès administrateur : messages communs aux appliances
    ('Identifiant, mot de passe ou code refusé.', 'Invalid user name, password or code.'),
    ("Saisir le code à 6 chiffres de l'application d'authentification.", 'Enter the 6-digit code from the authenticator app.'),
    ("Code incorrect : vérifier l'heure du téléphone, puis réessayer.", "Incorrect code: check the phone's clock, then try again."),
    ("Trop d'échecs : réessayer dans 5 minutes.", 'Too many failed attempts: try again in 5 minutes.'),
    ('Session expirée : se reconnecter.', 'Session expired: sign in again.'),
    ("Code d'enrôlement incorrect (affiché sur la console de la VM).", 'Incorrect enrolment code (shown on the VM console).'),
    ('Le compte administrateur existe déjà.', 'The administrator account already exists.'),
    ("Session d'enrôlement expirée : recommencer.", 'Enrolment session expired: start again.'),
    ('Identifiant : 3 à 32 caractères, minuscule en tête, puis minuscules, chiffres, « _ » ou « - ».',
     'User name: 3 to 32 characters, lowercase letter first, then lowercase letters, digits, "_" or "-".'),
    ('Mot de passe : 12 caractères minimum.', 'Password: at least 12 characters.'),
    ('Mot de passe : 256 caractères maximum.', 'Password: at most 256 characters.'),
    ('Les deux mots de passe diffèrent.', 'The two passwords differ.'),
    ('Mot de passe actuel incorrect.', 'Current password is incorrect.'),
    ('jeton anti-CSRF absent ou faux', 'anti-CSRF token missing or wrong'),
    # administration commune des applis locales : accès, système, mises à jour, alertes, journaux
    ('Confirmer avec le mot de passe ou le code TOTP.', 'Confirm with your password or TOTP code.'),
    ('réservé aux opérateurs et administrateurs', 'operators and administrators only'),
    ('rôle inconnu', 'unknown role'),
    ('jeton inconnu', 'unknown token'),
    ('nom du jeton : 1 à 64 caractères', 'token name: 1 to 64 characters'),
    ('durée de validité : 1 à 3650 jours', 'validity: 1 to 3650 days'),
    ('100 jetons au plus', '100 tokens at most'),
    ('secret trop long (500 caractères au plus)', 'secret too long (500 characters at most)'),
    ('certificat et clé PEM attendus', 'PEM certificate and key expected'),
    ('certificat : {0}', 'certificate: {0}'),
    ('la clé privée ne correspond pas au certificat', 'the private key does not match the certificate'),
    ('action inconnue', 'unknown action'),
    ('demande impossible : {0}', 'request failed: {0}'),
    ('version {0} déjà installée ou plus ancienne', 'version {0} already installed or older'),
    ("vérifier d'abord la source", 'check the source first'),
    ('révision inconnue', 'unknown revision'),
    ('fichier trop gros', 'file too large'),
    ('serveur injoignable : {0}', 'server unreachable: {0}'),
    ("source « fichier déposé » : déposer l'archive kbmc-<version>.tar.gz",
     'source "uploaded file": upload the kbmc-<version>.tar.gz archive'),
    ('version publiée illisible : {0}', 'unreadable published version: {0}'),
    ('archive illisible : {0}', 'unreadable archive: {0}'),
    ('archive vide', 'empty archive'),
    ('archive inattendue : {0}', 'unexpected archive: {0}'),
    ('membre refusé : {0}', 'rejected member: {0}'),
    ("version de l'archive différente de son nom", 'archive version differs from its name'),
    ('release {0} sans archive kbmc-{1}.tar.gz ou SHA256SUMS', 'release {0} without kbmc-{1}.tar.gz archive or SHA256SUMS'),
    ('{0} absent de SHA256SUMS', '{0} missing from SHA256SUMS'),
    ('empreinte SHA-256 de {0} différente de SHA256SUMS', 'SHA-256 of {0} differs from SHA256SUMS'),
    ('archive hors du dossier des mises à jour', 'archive outside the updates folder'),
    ("empreinte SHA-256 différente de celle contrôlée par l'administration",
     'SHA-256 differs from the one checked by the administration'),
    ('Keycloak injoignable : {0}', 'Keycloak unreachable: {0}'),
    ('émetteur annoncé différent : {0}', 'announced issuer differs: {0}'),
    ("Keycloak : émetteur (issuer) obligatoire pour l'activer", 'Keycloak: issuer required to enable it'),
    ('Keycloak : {0} : URL http(s) attendue', 'Keycloak: {0}: http(s) URL expected'),
    ("Keycloak n'est pas activé", 'Keycloak is not enabled'),
    ('retour Keycloak invalide ou expiré : recommencer', 'invalid or expired Keycloak callback: start again'),
    ('secret du client Keycloak absent', 'Keycloak client secret missing'),
    ('échange du code refusé par Keycloak (HTTP {0})', 'code exchange refused by Keycloak (HTTP {0})'),
    ('id_token refusé : {0}', 'id_token rejected: {0}'),
    ('aucun groupe autorisé pour kbmc : {0}', 'no group allowed for kbmc: {0}'),
    ('mot de passe du compte de liaison AD absent', 'AD bind account password missing'),
    ("compte de liaison AD refusé par l'annuaire", 'AD bind account rejected by the directory'),
    ('annuaire injoignable : {0}', 'directory unreachable: {0}'),
    ('Active Directory : serveur, base de recherche et compte de liaison obligatoires',
     'Active Directory: server, search base and bind account required'),
    ("Active Directory : certificat de l'autorité PEM attendu", 'Active Directory: PEM CA certificate expected'),
    ('serveur LDAP invalide : {0} (ldaps://dc01.exemple.lan:636)', 'invalid LDAP server: {0} (ldaps://dc01.example.lan:636)'),
    ('nom de groupe invalide : {0}', 'invalid group name: {0}'),
    ('adresse e-mail invalide : {0}', 'invalid e-mail address: {0}'),
    ('alertes : serveur, expéditeur et destinataires obligatoires', 'alerts: server, sender and recipients required'),
    ('envoi refusé : {0}', 'sending refused: {0}'),
    ('serveur syslog invalide : {0}', 'invalid syslog server: {0}'),
    ('syslog : serveur obligatoire', 'syslog: server required'),
    ('syslog injoignable : {0}', 'syslog unreachable: {0}'),
    ('syslog : service indisponible', 'syslog: service unavailable'),
    ('mises à jour : URL http(s) attendue', 'updates: http(s) URL expected'),
    ('mises à jour : URL obligatoire pour cette source', 'updates: URL required for this source'),
    ('disque des médias plein à plus de 90 %', 'media disk more than 90 % full'),
    ('réservé aux administrateurs', 'administrators only'),
    ('objet JSON attendu', 'JSON object expected'),
    ('compte inconnu (le compte principal ne se supprime pas)', 'unknown account (the main account cannot be deleted)'),
    ('datastore {0} introuvable ou hors périmètre', 'datastore {0} not found or out of scope'),
    ('des BMC simulées utilisent cet hyperviseur', 'simulated BMCs use this hypervisor'),
    ('BMC {0} existe déjà', 'BMC {0} already exists'),
    ('BMC {0} inconnue', 'unknown BMC {0}'),
    ('BMC inconnue', 'unknown BMC'),
    ('solution inconnue : {0}', 'unknown solution: {0}'),
    ('version inconnue', 'unknown version'),
    ('langue inconnue', 'unknown language'),
    ('relevé des ports impossible', 'port listing unavailable'),
    ("image connectée à une BMC : déconnectez-la d'abord", 'image connected to a BMC: disconnect it first'),
    ("secrets absents pour : {0} (exportez avec une phrase de passe, ou déclarez ces éléments dans l'interface)",
     'secrets missing for: {0} (export with a passphrase, or declare these items in the interface)'),
    ('schéma inconnu', 'unknown diagram'),
    ('JSON invalide : {0}', 'invalid JSON: {0}'),
    ('JSON invalide', 'invalid JSON'),
    ('YAML invalide : {0}', 'invalid YAML: {0}'),
    ('{0}:{1} injoignable : {2}', '{0}:{1} unreachable: {2}'),
    ('{0} injoignable : {1}', '{0} unreachable: {1}'),
    ('injoignable : {0}', 'unreachable: {0}'),
    ('serveur injoignable : {0}', 'server unreachable: {0}'),
    ('adresse IPv4 avec préfixe attendue (ex. {0})', 'IPv4 address with prefix expected (e.g. {0})'),
    ('adresse IPv4 attendue', 'IPv4 address expected'),
    ('phrase de passe : 12 caractères au moins', 'passphrase: at least 12 characters'),
    ('phrase de passe : 12 caractères minimum', 'passphrase: at least 12 characters'),
    ('certificat : {0}', 'certificate: {0}'),
    ('la clé privée ne correspond pas au certificat', 'the private key does not match the certificate'),
    # vSphere
    ('VM {0} introuvable', 'VM {0} not found'),
    ("datastore {0} non monté sur l'hôte de la VM", "datastore {0} not mounted on the VM's host"),
    ('empreinte TLS de {0} changée : {1} au lieu de {2}', 'TLS fingerprint of {0} changed: {1} instead of {2}'),
    ('changement UEFI / BIOS : la VM doit être éteinte', 'UEFI / BIOS change: the VM must be powered off'),
    ('dépôt de {0} incomplet sur {1}', 'upload of {0} to {1} incomplete'),
    ("la VM n'a pas de lecteur CD/DVD", 'the VM has no CD/DVD drive'),
    ('console indisponible : serveur éteint', 'console unavailable: server powered off'),
    ('ajout du port série (SOL) : la VM doit être éteinte', 'adding the serial port (SOL): the VM must be powered off'),
    ('tâche vSphere trop longue : {0}', 'vSphere task took too long: {0}'),
    ("arrêt propre impossible : VMware Tools absents de l'invité", 'graceful shutdown impossible: VMware Tools missing in the guest'),
    ("redémarrage propre impossible : VMware Tools absents de l'invité", 'graceful restart impossible: VMware Tools missing in the guest'),
    ('identifiants vCenter refusés', 'vCenter credentials rejected'),
    ('connexion à {0} impossible : {1}', 'cannot connect to {0}: {1}'),
    ('hyperviseur {0} non déclaré', 'hypervisor {0} not declared'),
    ("mot de passe de l'hyperviseur {0} absent", 'password of hypervisor {0} missing'),
    ('second lecteur (RemovableDisk) absent de la VM', 'second drive (RemovableDisk) missing from the VM'),
    # média virtuel
    ("chemin d'image non reconnu : {0} (http(s)://…, serveur:/chemin ou //serveur/partage/…)",
     'image path not recognised: {0} (http(s)://…, server:/path or //server/share/…)'),
    ("chemin d'image vide ou invalide", 'image path empty or invalid'),
    ('{0} : image .iso ou .img attendue', '{0}: .iso or .img image expected'),
    ('outil nfs-cp (libnfs-utils) absent', 'nfs-cp tool (libnfs-utils) missing'),
    ('outil smbclient absent', 'smbclient tool missing'),
    ('image trop grosse (64 Gio au plus)', 'image too large (64 GiB at most)'),
    ('{0} : téléchargement incomplet ({1}/{2} octets)', '{0}: incomplete download ({1}/{2} bytes)'),
    ('image vide', 'empty image'),
    ('image absente du cache local', 'image missing from the local cache'),
    # fichier de configuration
    ('fichier trop gros (8 Mio au plus)', 'file too large (8 MiB at most)'),
    ('document attendu : un dictionnaire (format, version, sections)', 'document expected: a mapping (format, version, sections)'),
    ('format « {0} » attendu', 'format "{0}" expected'),
    ('version {0} attendue', 'version {0} expected'),
    ('ce fichier contient des secrets chiffrés : phrase de passe requise', 'this file contains encrypted secrets: passphrase required'),
    ('phrase de passe incorrecte ou secrets altérés', 'wrong passphrase or tampered secrets'),
    ('secrets : {0}', 'secrets: {0}'),
    ('clé en double : {0}', 'duplicate key: {0}'),
    ('{0} : 1 à 20 caractères ASCII imprimables, sans espace', '{0}: 1 to 20 printable ASCII characters, no space'),
    ("réseau d'administration statique : adresse requise", 'static administration network: address required'),
    ("réseau d'administration en DHCP : adresse et passerelle à laisser vides", 'DHCP administration network: leave address and gateway empty'),
    ('modèle {0} non proposé pour {1} ({2})', 'model {0} not offered for {1} ({2})'),
    ('licence {0} non proposée pour {1} ({2})', 'license {0} not offered for {1} ({2})'),
    ('version de firmware {0} invalide pour {1} (exemple : {2})', 'firmware version {0} is not valid for {1} (example: {2})'),
    ('numéro de série : {0} caractères pour {1}', 'serial number: {0} characters for {1}'),
    ('emplacement de compte {0} hors de {1}-{2} pour {3}', 'account slot {0} outside {1}-{2} for {3}'),
    ('nom de compte {0} : {1} caractères au plus pour {2}', 'account name {0}: {1} characters at most for {2}'),
    ('emplacement de compte en double', 'duplicate account slot'),
    ('nom de compte en double', 'duplicate account name'),
    ('au moins un compte Administrator actif requis', 'at least one enabled Administrator account required'),
    ('passerelle hors du réseau de la BMC', "gateway outside the BMC's network"),
    ('certificat importé : pem requis', 'imported certificate: pem required'),
    ("nom de compte d'administration en double", 'duplicate administration account name'),
    ("identifiant d'hyperviseur en double", 'duplicate hypervisor identifier'),
    ('serveur NTP {0} invalide', 'invalid NTP server {0}'),
    ("mot de passe de l'hyperviseur {0} invalide", 'invalid password for hypervisor {0}'),
    ('secret TOTP du compte {0} invalide', 'invalid TOTP secret for account {0}'),
    ('clé privée de {0} invalide', 'invalid private key for {0}'),
    ('BMC {0} en double', 'duplicate BMC {0}'),
    ('IP {0} attribuée à deux BMC', 'IP {0} assigned to two BMCs'),
    ("IP {0} déjà utilisée par l'administration de l'appliance", 'IP {0} already used by the appliance administration'),
    ('BMC {0} : hyperviseur {1} non déclaré', 'BMC {0}: hypervisor {1} not declared'),
    ('VM {0} liée à deux BMC', 'VM {0} linked to two BMCs'),
    ('compte {0} invalide', 'invalid account {0}'),
    ('port série {0} attribué deux fois', 'serial port {0} assigned twice'),
    ('BMC {0} invalide', 'invalid BMC {0}'),
    ('{0} invalide', 'invalid {0}'),
    ('mot de passe du compte root', 'root account password'),
    ('mot de passe', 'password'),
    ('déjà attribuée à une autre BMC', 'already assigned to another BMC'),
    ('répond déjà sur le réseau (ping ou ARP)', 'already answers on the network (ping or ARP)'),
    ('{0} : {1}', '{0}: {1}'),
    # sauvegarde de l'application (.kbak)
    ('sauvegarde introuvable', 'backup not found'),
    ('aucune destination réglée', 'no destination set'),
    ('Restauration : confirmer avec le code TOTP (compte avec double authentification) ou le mot de passe.',
     'Restore: confirm with the TOTP code (account with two-factor authentication) or the password.'),
    ("assistant de premier démarrage terminé : Administration › Sauvegarde de l'application",
     'first-start wizard finished: Administration › Application backup'),
]

# anglais (messages de pydantic) → français
EN_FR: list[tuple[str, str]] = [
    ('Value error, {0}', '{0}'),
    ('Field required', 'champ obligatoire'),
    ('Extra inputs are not permitted', 'champ inconnu'),
    ('Input should be a valid string', 'texte attendu'),
    ('Input should be a valid integer', 'nombre entier attendu'),
    ('Input should be a valid integer, unable to parse string as an integer', 'nombre entier attendu'),
    ('Input should be a valid boolean', 'booléen attendu (true / false)'),
    ('Input should be a valid dictionary', 'dictionnaire attendu'),
    ('Input should be a valid list', 'liste attendue'),
    ('Input should be {0}', 'valeur attendue : {0}'),
    ('Input should be greater than or equal to {0}', 'valeur supérieure ou égale à {0} attendue'),
    ('Input should be less than or equal to {0}', 'valeur inférieure ou égale à {0} attendue'),
    ('String should have at least {0} characters', '{0} caractères au moins'),
    ('String should have at most {0} characters', '{0} caractères au plus'),
    ("String should match pattern '{0}'", "le texte doit suivre le motif '{0}'"),
    ('{0} : {1}', '{0} : {1}'),
]


def _compiler(cat):
    out = []
    for src, dst in cat:
        parts = re.split(r'\{(\d)\}', src)
        rx = ''.join(re.escape(p) if i % 2 == 0 else f'(?P<g{p}>.+?)' for i, p in enumerate(parts))
        out.append((len(''.join(parts[::2])), re.compile(rx + r'\Z', re.S), dst))
    # le modèle au texte fixe le plus long d'abord : « serveur injoignable : {0} » avant « {0} injoignable : {1} »
    return [(rx, dst) for _, rx, dst in sorted(out, key=lambda x: -x[0])]


_FR_EN, _EN_FR = _compiler(FR_EN), _compiler(EN_FR)


def _appliquer(msg: str, cat, prof: int = 0) -> str:
    if prof > 4:
        return msg
    for rx, dst in cat:
        m = rx.match(msg)
        if m:
            r = dst
            for k, v in m.groupdict().items():
                r = r.replace('{' + k[1:] + '}', _appliquer(v, cat, prof + 1))
            return r
    return msg


def traduire(msg: str, langue: str) -> str:
    """Message dans la langue demandée (« fr » ou « en ») ; un message composé « a ; b » est traduit par partie."""
    if not msg:
        return msg
    cat = _FR_EN if langue == 'en' else _EN_FR
    return '; '.join(_appliquer(p, cat) for p in str(msg).split('; '))


def langue_requete(request) -> str:
    """Langue de l'interface qui appelle : en-tête X-Kbmc-Langue, sinon Accept-Language, sinon français."""
    v = (request.headers.get('x-kbmc-langue') or '').lower()
    if v in ('fr', 'en'):
        return v
    al = (request.headers.get('accept-language') or '').lower()
    return 'fr' if al.startswith('fr') else 'en' if al else 'fr'
