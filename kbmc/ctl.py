"""kbmc-ctl : commandes de console de l'appliance (root ; compte console kbmc-ops par sudo).

  sudo kbmc-ctl reset-admin          supprime le mot de passe et la double authentification du compte administrateur,
                                     ferme les sessions, écrit un nouveau code d'enrôlement et l'affiche
  sudo kbmc-ctl enroll-code [--new]  affiche (ou renouvelle) le code d'enrôlement tant qu'aucun compte n'existe
  kbmc-ctl version                   version de kbmc
  kbmc-ctl console-password          (interne, unité kbmc-console.service) mot de passe du compte console déposé
                                     par le service après l'enrôlement ou un changement de mot de passe
  kbmc-ctl action                    (interne, unité kbmc-action.service) action demandée par l'administration :
                                     redémarrer, éteindre, installer une mise à jour contrôlée
"""
from __future__ import annotations

import json
import os
import pwd
import shutil
import subprocess
import sys
import tarfile
import time

from . import VERSION, acces, store

DATA = os.environ.get('KBMC_DATA', '/var/lib/kbmc')


def _proprietaire():
    """Fichiers de l'état rendus au compte du service (root ne doit rien y laisser à son nom)."""
    try:
        u = pwd.getpwnam('kbmc')
    except KeyError:
        return
    for racine, dossiers, fichiers in os.walk(DATA):
        for n in [racine] + [os.path.join(racine, x) for x in dossiers + fichiers]:
            os.chown(n, u.pw_uid, u.pw_gid)


def _systemctl(*a):
    return subprocess.run(['systemctl', *a], capture_output=True, text=True, timeout=120)


def _banniere():
    from .firstboot import banniere, config_lecture_seule
    banniere(config_lecture_seule())


def reset_admin() -> str:
    from .engine import Appliance
    actif = _systemctl('is-active', '--quiet', 'kbmc.service').returncode == 0
    if actif:                    # le service garde la configuration en mémoire : arrêt pendant la réinitialisation
        _systemctl('stop', 'kbmc.service')
    try:
        app = Appliance(DATA)
        cfg, sec = app.copie()
        cfg.admin.password_hash = None
        sec.admin_totp = None
        app.enregistrer(cfg, sec, 'console', 'admin.reset', {'compte': cfg.admin.username})
        store.x('DELETE FROM sessions')
        store.x("DELETE FROM kv WHERE cle IN ('totp-enrolement', 'mdp-ovf') OR cle LIKE 'enrolement:%' "
                "OR cle LIKE 'totp-connexion:%' OR cle LIKE 'totp-attente:%'")
        code = acces.code_enrolement(DATA, renouveler=True)
        _proprietaire()
        _banniere()
    finally:
        if actif:
            _systemctl('start', 'kbmc.service')
    return code


def enroll_code(nouveau: bool) -> str | None:
    from .firstboot import config_lecture_seule
    if config_lecture_seule().admin.password_hash is not None:
        return None
    code = acces.code_enrolement(DATA, renouveler=nouveau)
    _proprietaire()
    _banniere()
    return code


def console_password() -> str:
    f = os.path.join(DATA, acces.DEMANDE_CONSOLE)
    if not os.path.exists(f):
        return 'aucune demande'
    mdp = open(f, encoding='utf-8').read()
    os.unlink(f)
    return acces.appliquer_mdp_console(mdp)


OPT = '/opt/kbmc'


def installer_maj(archive: str, attendu: str) -> str:
    """Archive contrôlée (membres, version, SHA-256 demandé) → /opt/kbmc ; ancienne copie dans /opt/kbmc.prev ;
    kbmc-ctl et unités systemd repris de l'archive ; VERSION et BUILD de l'OVA gardés."""
    from . import maj
    archive = os.path.realpath(archive)
    if not archive.startswith(os.path.join(DATA, 'maj') + os.sep):
        raise maj.ErreurMaj('archive hors du dossier des mises à jour')
    if maj.sha256(archive) != attendu:
        raise maj.ErreurMaj('empreinte SHA-256 différente de celle contrôlée par l\'administration')
    v = maj.controler_archive(archive)
    neuf, prec = OPT + '.new', OPT + '.prev'
    shutil.rmtree(neuf, ignore_errors=True)
    tmp = neuf + '.x'
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp)
    with tarfile.open(archive, 'r:gz') as t:
        t.extractall(tmp, filter='data')
    os.rename(os.path.join(tmp, f'kbmc-{v}'), neuf)
    shutil.rmtree(tmp, ignore_errors=True)
    for f in ('VERSION', 'BUILD'):
        if os.path.exists(os.path.join(OPT, f)):
            shutil.copy2(os.path.join(OPT, f), os.path.join(neuf, f))
    for racine, dossiers, fichiers in os.walk(neuf):
        os.chown(racine, 0, 0)
        os.chmod(racine, 0o755)
        for n in fichiers:
            os.chown(os.path.join(racine, n), 0, 0)
            os.chmod(os.path.join(racine, n), 0o644)
    shutil.rmtree(prec, ignore_errors=True)
    if os.path.exists(OPT):
        os.rename(OPT, prec)
    os.rename(neuf, OPT)
    ctl = os.path.join(OPT, 'appliance', 'kbmc-ctl')
    if os.path.exists(ctl):
        shutil.copy2(ctl, '/usr/sbin/kbmc-ctl')
        os.chmod('/usr/sbin/kbmc-ctl', 0o755)
    unites = os.path.join(OPT, 'appliance', 'systemd')
    if os.path.isdir(unites):
        for n in os.listdir(unites):
            if n.startswith('kbmc'):
                shutil.copy2(os.path.join(unites, n), os.path.join('/etc/systemd/system', n))
                os.chmod(os.path.join('/etc/systemd/system', n), 0o644)
        _systemctl('daemon-reload')
        _systemctl('enable', 'kbmc-action.path')
        _systemctl('start', 'kbmc-action.path')
    os.unlink(archive)
    _systemctl('restart', 'kbmc.service')
    return v


def action() -> str:
    """Demande déposée par le service (action.demande, compte kbmc) : liste fermée d'actions."""
    from . import maj, systeme
    f = os.path.join(DATA, systeme.DEMANDE)
    if not os.path.exists(f):
        return 'aucune demande'
    try:
        d = json.load(open(f, encoding='utf-8'))
    except ValueError:
        d = {}
    os.unlink(f)
    a = d.get('action')
    if a not in systeme.ACTIONS or time.time() - float(d.get('ts', 0)) > 600:
        return f'demande refusée : {a!r}'
    if a == 'reboot':
        _systemctl('reboot')
    elif a == 'poweroff':
        _systemctl('poweroff')
    elif a == 'restart':
        _systemctl('restart', 'kbmc.service')
    else:
        try:
            v = installer_maj(str(d.get('archive', '')), str(d.get('sha256', '')))
            etat = {'ok': True, 'version': v, 'ts': time.time()}
        except (maj.ErreurMaj, OSError, tarfile.TarError) as e:
            etat = {'ok': False, 'erreur': str(e), 'ts': time.time()}
        with open(os.path.join(DATA, 'maj', 'resultat.json'), 'w') as h:
            json.dump(etat, h)
        _proprietaire()
        return json.dumps(etat, ensure_ascii=False)
    return a


def main(argv=None) -> int:
    a = list(sys.argv[1:] if argv is None else argv)
    cmd = a[0] if a else ''
    if cmd == 'version':
        print(f'kbmc {VERSION}')
        return 0
    if cmd not in ('reset-admin', 'enroll-code', 'console-password', 'action'):
        print(__doc__)
        return 2
    if os.geteuid() != 0:
        print('kbmc-ctl : root requis / root required (sudo kbmc-ctl …)', file=sys.stderr)
        return 1
    if cmd == 'reset-admin':
        code = reset_admin()
        print(f'Compte administrateur réinitialisé ; nouveau code d\'enrôlement : {code}')
        print(f'Administrator account reset; new enrolment code: {code}')
    elif cmd == 'enroll-code':
        code = enroll_code('--new' in a)
        print(code or 'Le compte administrateur existe déjà (sudo kbmc-ctl reset-admin pour le réinitialiser).\n'
                      'The administrator account already exists (sudo kbmc-ctl reset-admin to reset it).')
    elif cmd == 'action':
        print(action())
    else:
        print(console_password())
    return 0
