"""Accès administrateur de l'appliance, règle commune des appliances du projet (kstore, kastel, kbmc, kassette,
kigrate) : compte par défaut, code d'enrôlement, double authentification facultative, compte console de secours,
bannière de la console, limite des échecs de connexion.

Fichiers de l'état (/var/lib/kbmc) :
  enroll-code        code d'enrôlement XXXX-XXXX-XXXX-XXXX (0600), présent tant qu'aucun mot de passe admin n'existe
  console.demande    mot de passe à donner au compte console, déposé par le service, consommé par root (0600)
Clés de la base (table kv) :
  totp-enrolement    compte qui doit enregistrer son application d'authentification à la première connexion
  mdp-ovf            le mot de passe admin vient des propriétés OVF (lisible dans vCenter) : changement proposé
  assistant-a-faire  posée quand le compte admin vient d'être créé (premier démarrage, enrôlement), retirée par
                     « Terminé » : l'assistant ne s'affiche que si elle est présente, jamais après une mise à jour
                     d'une appliance déjà enrôlée (l'ancienne clé assistant-fini, absente, le faisait réapparaître)
"""
from __future__ import annotations

import os
import re
import secrets
import subprocess
import threading
import time

COMPTE_DEFAUT = 'kbmc-admin'
COMPTE_CONSOLE = 'kbmc-ops'
IDENTIFIANT = r'^[a-z][a-z0-9_-]{2,31}$'
FICHIER_CODE = 'enroll-code'
DEMANDE_CONSOLE = 'console.demande'
ASSISTANT = 'assistant-a-faire'          # clé kv : assistant de premier démarrage à suivre
ISSUE = '/etc/issue.d/kbmc.issue'

# messages communs (texte source français, version anglaise dans messages.py)
REFUS = 'Identifiant, mot de passe ou code refusé.'
TOTP_REQUIS = 'Saisir le code à 6 chiffres de l\'application d\'authentification.'
TOTP_FAUX = 'Code incorrect : vérifier l\'heure du téléphone, puis réessayer.'
TROP_ESSAIS = 'Trop d\'échecs : réessayer dans 5 minutes.'
SESSION = 'Session expirée : se reconnecter.'
CODE_FAUX = 'Code d\'enrôlement incorrect (affiché sur la console de la VM).'
DEJA_FAIT = 'Le compte administrateur existe déjà.'
EXPIRE = 'Session d\'enrôlement expirée : recommencer.'
MSG_IDENTIFIANT = ('Identifiant : 3 à 32 caractères, minuscule en tête, puis minuscules, chiffres, « _ » ou « - ».')
MDP_DIFFERENTS = 'Les deux mots de passe diffèrent.'
MDP_ACTUEL = 'Mot de passe actuel incorrect.'


def identifiant_valide(nom: str) -> bool:
    return bool(re.fullmatch(IDENTIFIANT, nom or ''))


def vrai(v) -> bool:
    """Booléen d'une propriété OVF : « true » (toute casse) = vrai, toute autre valeur = faux."""
    return str(v or '').strip().lower() == 'true'


# ------------------------------------------------------------------------------------------------ code d'enrôlement
def nouveau_code() -> str:
    return '-'.join(secrets.token_hex(2).upper() for _ in range(4))


def code_enrolement(dossier: str, creer: bool = True, renouveler: bool = False) -> str | None:
    """Code du fichier enroll-code (créé si absent et creer=True)."""
    f = os.path.join(dossier, FICHIER_CODE)
    if renouveler and os.path.exists(f):
        os.unlink(f)
    if not os.path.exists(f):
        if not creer:
            return None
        fd = os.open(f, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'w') as h:
            h.write(nouveau_code() + '\n')
    return open(f).read().strip()


def code_correct(saisi: str, attendu: str | None) -> bool:
    s = re.sub(r'[\s-]', '', str(saisi or '')).upper()
    return bool(attendu) and secrets.compare_digest(s, attendu.replace('-', ''))


def effacer_code(dossier: str):
    f = os.path.join(dossier, FICHIER_CODE)
    if os.path.exists(f):
        os.unlink(f)


# ------------------------------------------------------------------------------------------------ limite des échecs
class Limiteur:
    """5 échecs en 5 minutes depuis une adresse : refus temporaire (HTTP 429)."""

    def __init__(self, nombre: int = 5, fenetre: float = 300):
        self.nombre, self.fenetre = nombre, fenetre
        self._echecs: dict[str, list[float]] = {}
        self._verrou = threading.Lock()

    def bloque(self, ip: str) -> bool:
        with self._verrou:
            t = time.time()
            l = [x for x in self._echecs.get(ip, []) if t - x < self.fenetre]
            self._echecs[ip] = l
            return len(l) >= self.nombre

    def echec(self, ip: str):
        with self._verrou:
            self._echecs.setdefault(ip, []).append(time.time())

    def reussite(self, ip: str):
        with self._verrou:
            self._echecs.pop(ip, None)


# ------------------------------------------------------------------------------------------------ compte console
def demander_mdp_console(dossier: str, mdp: str):
    """Le service (compte kbmc, sans privilège) dépose le mot de passe du compte admin pour le compte console ;
    l'unité kbmc-console.path le fait appliquer par root (kbmc-ctl console-password), qui efface le fichier.
    Actif seulement dans l'appliance (KBMC_CONSOLE_SYNC=1 dans kbmc.service)."""
    if os.environ.get('KBMC_CONSOLE_SYNC') != '1' or not mdp_console_valide(mdp):
        return
    f = os.path.join(dossier, DEMANDE_CONSOLE)
    tmp = f + '.tmp'
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w') as h:
        h.write(mdp)
    os.replace(tmp, f)


def mdp_console_valide(mdp: str) -> bool:
    return 12 <= len(mdp) <= 256 and not any(c in mdp for c in '\n\r\0')


def appliquer_mdp_console(mdp: str) -> str:
    """Exécuté par root : mot de passe du compte console kbmc-ops, compte déverrouillé. Rend un compte rendu."""
    if not mdp_console_valide(mdp):
        return f'compte console {COMPTE_CONSOLE} : mot de passe refusé, inchangé'
    try:
        subprocess.run(['id', COMPTE_CONSOLE], check=True, capture_output=True)
        subprocess.run(['chpasswd'], input=f'{COMPTE_CONSOLE}:{mdp}\n', text=True, check=True, capture_output=True)
        subprocess.run(['usermod', '-U', COMPTE_CONSOLE], check=False, capture_output=True)
    except (OSError, subprocess.CalledProcessError):
        return f'compte console {COMPTE_CONSOLE} absent : mot de passe console inchangé'
    return f'compte console {COMPTE_CONSOLE} : même mot de passe que le compte administrateur'


# ------------------------------------------------------------------------------------------------ bannière
def empreinte_certificat(fichier: str) -> str | None:
    if not os.path.exists(fichier):
        return None
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes
    c = x509.load_pem_x509_certificate(open(fichier, 'rb').read())
    return ':'.join(f'{b:02X}' for b in c.fingerprint(hashes.SHA256()))


def texte_banniere(version: str, adresse: str | None, empreinte: str | None, compte: str | None,
                   code: str | None, messages: list[str] | None = None) -> str:
    """Bannière de la console (/etc/issue.d/kbmc.issue), en français et en anglais. « \\4 » : adresse IPv4 remplie par
    agetty tant que l'adresse n'est pas connue."""
    lignes = ['', f'kbmc {version} - simulateur de BMC / BMC simulator',
              f'Administration : https://{adresse or chr(92) + "4"}/']
    if empreinte:
        lignes.append(f'Empreinte du certificat / certificate fingerprint : {empreinte}')
    if compte:
        lignes.append(f'Compte administrateur / administrator account : {compte}')
    if code:
        lignes += [f'Code d\'enrôlement / enrolment code : {code}',
                   '  À saisir dans l\'interface web pour créer le compte administrateur.',
                   '  Enter it in the web interface to create the administrator account.']
    lignes += [*(messages or []),
               f'Mot de passe oublié / forgotten password : connexion console {COMPTE_CONSOLE}, '
               f'puis « sudo kbmc-ctl reset-admin »', '']
    return '\n'.join(lignes) + '\n'


def ecrire_banniere(texte: str):
    os.makedirs(os.path.dirname(ISSUE), exist_ok=True)
    with open(ISSUE, 'w', encoding='utf-8') as f:
        f.write(texte)
    subprocess.run(['agetty', '--reload'], capture_output=True, timeout=10)
