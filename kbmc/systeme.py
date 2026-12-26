"""Page Système de l'administration : état de la machine, demandes d'actions root.

Le service tourne sous le compte kbmc, sans privilège. Les actions qui exigent root (redémarrer, éteindre, installer
une mise à jour) sont déposées dans /var/lib/kbmc/action.demande (JSON, 0600) ; l'unité kbmc-action.path les fait
exécuter par « kbmc-ctl action » (liste fermée d'actions), qui efface la demande.
"""
from __future__ import annotations

import json
import os
import platform
import subprocess
import time

ACTIONS = ('reboot', 'poweroff', 'restart', 'update')   # restart : service relancé (nouveau certificat HTTPS)
DEMANDE = 'action.demande'


def _lire(f: str) -> str:
    try:
        return open(f, encoding='utf-8').read()
    except OSError:
        return ''


def os_release() -> str:
    for l in _lire('/etc/os-release').splitlines():
        if l.startswith('PRETTY_NAME='):
            return l.split('=', 1)[1].strip().strip('"')
    return platform.platform()


def machine(cfg) -> dict:
    """Nom d'hôte, système, version, en service depuis, charge, mémoire, heure (synchronisée ou non), fuseau, NTP."""
    from . import VERSION
    up = _lire('/proc/uptime').split()
    mem = {}
    for l in _lire('/proc/meminfo').splitlines():
        k, _, v = l.partition(':')
        if k in ('MemTotal', 'MemAvailable'):
            mem[k] = int(v.split()[0]) * 1024
    sync = None
    try:
        r = subprocess.run(['timedatectl', 'show', '-p', 'NTPSynchronized', '--value'], capture_output=True,
                           text=True, timeout=5)
        if r.returncode == 0 and r.stdout.strip() in ('yes', 'no'):
            sync = r.stdout.strip() == 'yes'
    except (OSError, subprocess.TimeoutExpired):
        pass
    return {'hostname': platform.node(), 'hostname_config': cfg.system.hostname, 'systeme': os_release(),
            'noyau': platform.release(), 'version': VERSION,
            'depuis': time.time() - float(up[0]) if up else None,
            'charge': [float(x) for x in _lire('/proc/loadavg').split()[:3]] or None,
            'memoire': {'totale': mem.get('MemTotal'), 'disponible': mem.get('MemAvailable')},
            'heure': time.time(), 'synchronisee': sync, 'fuseau': cfg.system.timezone, 'ntp': cfg.system.ntp}


def demander(dossier: str, action: str, **params):
    """Dépose une demande pour root (kbmc-action.path)."""
    if action not in ACTIONS:
        raise ValueError(f'action inconnue : {action}')
    f = os.path.join(dossier, DEMANDE)
    tmp = f + '.tmp'
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w') as h:
        json.dump({'action': action, 'ts': time.time(), **params}, h)
    os.replace(tmp, f)
