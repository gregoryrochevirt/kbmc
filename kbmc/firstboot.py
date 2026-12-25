"""Premier démarrage de l'appliance (exécuté par root avant le service kbmc) et application du réseau.

Sources, dans cet ordre :
  1. propriétés OVF (vSphere : environnement OVF lu par open-vm-tools) :
       kbmc.config       fichier de configuration kbmc-config encodé en base64 (YAML ou JSON)
       kbmc.config_url   URL HTTP(S) d'un fichier de configuration
       kbmc.passphrase   phrase de passe de la section « secrets » chiffrée du fichier
       kbmc.hostname, kbmc.ip (adresse/préfixe, vide : DHCP), kbmc.gateway, kbmc.dns (liste séparée par des virgules)
       kbmc.admin_password  mot de passe initial du compte admin (sinon : code d'installation affiché sur la console)
  2. fichier /boot/kbmc-config.yaml (ou .json) s'il existe (appliance installée hors vSphere).
Le fichier est validé comme dans l'interface ; une erreur est affichée sur la console et le service démarre vide.

  python3 -m kbmc firstboot            premier démarrage (une seule fois : marqueur /var/lib/kbmc/.firstboot)
  python3 -m kbmc firstboot --reseau   réécrit la configuration systemd-networkd depuis la configuration courante
"""
from __future__ import annotations

import base64
import json
import os
import pwd
import secrets
import subprocess
import sys
import urllib.request
import xml.etree.ElementTree as ET

from . import configfile as cf, crypto
from .messages import traduire

DATA = os.environ.get('KBMC_DATA', '/var/lib/kbmc')
RESEAU = '/etc/systemd/network/10-kbmc-admin.network'
OVF_NS = '{http://schemas.dmtf.org/ovf/environment/1}'


def proprietes_ovf() -> dict:
    try:
        r = subprocess.run(['vmware-rpctool', 'info-get guestinfo.ovfEnv'], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return {}
    if r.returncode != 0 or not r.stdout.strip():
        return {}
    try:
        x = ET.fromstring(r.stdout)
    except ET.ParseError:
        return {}
    out = {}
    for p in x.iter(f'{OVF_NS}Property'):
        out[p.get(f'{OVF_NS}key')] = p.get(f'{OVF_NS}value') or ''
    return out


def texte_config(p: dict) -> str | None:
    if p.get('kbmc.config'):
        return base64.b64decode(p['kbmc.config'].strip()).decode('utf-8')
    if p.get('kbmc.config_url'):
        with urllib.request.urlopen(p['kbmc.config_url'], timeout=30) as r:   # noqa: S310 — URL donnée par l'administrateur
            return r.read(8 << 20).decode('utf-8')
    for f in ('/boot/kbmc-config.yaml', '/boot/kbmc-config.json'):
        if os.path.exists(f):
            return open(f, encoding='utf-8').read()
    return None


def fichier_reseau(c: cf.KbmcConfig) -> str:
    a = c.network.admin
    nom = a.interface or 'en* eth*'
    lignes = ['# Écrit par kbmc (configuration : network.admin)', '[Match]', f'Name={nom}', '', '[Network]']
    if a.mode == 'static' and a.address:
        lignes.append(f'Address={a.address}')
        if a.gateway:
            lignes.append(f'Gateway={a.gateway}')
        lignes += [f'DNS={d}' for d in a.dns]
        if a.search:
            lignes.append('Domains=' + ' '.join(a.search))
    else:
        lignes.append('DHCP=ipv4')
    lignes += ['IPv6AcceptRA=no', 'KeepConfiguration=static', '']
    return '\n'.join(lignes)


def appliquer_systeme(c: cf.KbmcConfig):
    t = fichier_reseau(c)
    ancien = open(RESEAU).read() if os.path.exists(RESEAU) else ''
    if t != ancien:
        with open(RESEAU, 'w') as f:
            f.write(t)
        subprocess.run(['networkctl', 'reload'], capture_output=True, timeout=30)
        subprocess.run(['networkctl', 'reconfigure', *(c.network.admin.interface and [c.network.admin.interface] or [])],
                       capture_output=True, timeout=30)
    subprocess.run(['hostnamectl', 'set-hostname', c.system.hostname], capture_output=True, timeout=10)
    subprocess.run(['timedatectl', 'set-timezone', c.system.timezone], capture_output=True, timeout=10)
    if c.system.ntp:
        os.makedirs('/etc/systemd/timesyncd.conf.d', exist_ok=True)
        with open('/etc/systemd/timesyncd.conf.d/kbmc.conf', 'w') as f:
            f.write('[Time]\nNTP=' + ' '.join(c.system.ntp) + '\n')
        subprocess.run(['systemctl', 'restart', 'systemd-timesyncd'], capture_output=True, timeout=30)


# Console texte de la VM : français et anglais, en ASCII (police de la console sans tirets typographiques).
ENTETE = 'kbmc - simulateur de BMC / BMC simulator'
CODE = "Code d'installation / setup code (premier mot de passe admin / first admin password) : {}"


def ecrire_issue(lignes: list[str]):
    os.makedirs('/etc/issue.d', exist_ok=True)
    with open('/etc/issue.d/kbmc.issue', 'w') as f:
        f.write('\n'.join(lignes) + '\n\n')


def config_lecture_seule() -> cf.KbmcConfig:
    """Configuration courante lue sans écrire dans la base (exécuté par root : aucun fichier créé sous root)."""
    import sqlite3
    db = os.path.join(DATA, 'kbmc.db')
    if not os.path.exists(db):
        return cf.KbmcConfig()
    with sqlite3.connect(f'file:{db}?mode=ro', uri=True) as cnx:
        r = cnx.execute("SELECT valeur FROM kv WHERE cle='config'").fetchone()
    try:                     # fichiers -wal / -shm éventuellement créés à l'ouverture : rendus au compte du service
        u = pwd.getpwnam('kbmc')
        for suffixe in ('-wal', '-shm'):
            if os.path.exists(db + suffixe):
                os.chown(db + suffixe, u.pw_uid, u.pw_gid)
    except KeyError:
        pass
    return cf.validate(json.loads(r[0])) if r else cf.KbmcConfig()


def principal(args: list[str]) -> int:
    """Toute erreur est affichée sur la console de la VM (/etc/issue.d) : l'appliance n'a pas de SSH."""
    try:
        return _principal(args)
    except Exception as e:  # noqa: BLE001 — rapport à la console puis échec de l'unité systemd
        import traceback
        ecrire_issue(['kbmc - premier demarrage en echec / first boot failed:', *traceback.format_exception_only(e)[-1:],
                      'Journal / log: journalctl -u kbmc-firstboot'])
        raise


def _principal(args: list[str]) -> int:
    from .engine import Appliance
    if '--reseau' in args:
        c = config_lecture_seule()
        appliquer_systeme(c)
        a = c.network.admin
        adresse = a.address.split('/')[0] if a.address else '\\4'
        issue = [ENTETE, f'Administration : https://{adresse}/']
        f = os.path.join(DATA, 'setup-code')
        if c.admin.password_hash is None and os.path.exists(f):
            issue.append(CODE.format(open(f).read().strip()))
        ecrire_issue(issue)
        return 0
    marqueur = os.path.join(DATA, '.firstboot')
    if os.path.exists(marqueur):
        return 0
    os.makedirs(DATA, exist_ok=True)
    p = proprietes_ovf()
    messages = []
    cfg, sec = cf.KbmcConfig(), cf.Secrets()
    try:
        t = texte_config(p)
        if t:
            cfg = cf.load(t)
            if cfg.secrets is not None:
                sec = cf.decrypt_secrets(cfg.secrets, p.get('kbmc.passphrase') or None)
            cfg = cfg.model_copy(update={'secrets': None, 'meta': None})
            messages.append(f'kbmc : fichier de configuration applique / configuration file applied ({len(cfg.bmcs)} BMC).')
    except (cf.ConfigError, OSError, ValueError) as e:
        messages.append(f'kbmc : fichier de configuration refuse / configuration file rejected: {traduire(str(e), "en")}')
        cfg, sec = cf.KbmcConfig(), cf.Secrets()
    if p.get('kbmc.hostname'):
        cfg.system.hostname = p['kbmc.hostname']
    if p.get('kbmc.ip'):
        cfg.network.admin = cf.AdminNet(mode='static', address=p['kbmc.ip'], gateway=p.get('kbmc.gateway') or None,
                                        dns=[x.strip() for x in p.get('kbmc.dns', '').split(',') if x.strip()],
                                        interface=cfg.network.admin.interface)
    if p.get('kbmc.admin_password'):
        pol = crypto.password_policy(p['kbmc.admin_password'])
        if pol:
            messages.append(f'kbmc : kbmc.admin_password ignore / ignored ({traduire(pol, "en")}).')
        else:
            cfg.admin.password_hash = crypto.hash_password(p['kbmc.admin_password'])
    cfg = cf.validate(cf.to_dict(cfg))
    app = Appliance(DATA)
    try:
        app.enregistrer(cfg, sec, 'firstboot', 'config.premier_demarrage', {'bmcs': len(cfg.bmcs)})
    except (cf.ConfigError, ValueError) as e:
        messages.append(f'kbmc : configuration refusee / rejected: {traduire(str(e), "en")}')
    appliquer_systeme(app.config)
    a = app.config.network.admin
    adresse = a.address.split('/')[0] if a.address else '\\4'
    issue = [ENTETE, f'Administration : https://{adresse}/', *messages]
    if app.config.admin.password_hash is None:
        code = secrets.token_hex(4).upper()
        f = os.path.join(DATA, 'setup-code')
        with open(f, 'w') as h:
            h.write(code + '\n')
        os.chmod(f, 0o600)
        issue.append(CODE.format(code))
    ecrire_issue(issue)
    try:
        u = pwd.getpwnam('kbmc')
        for racine, dossiers, fichiers in os.walk(DATA):
            for n in [racine] + [os.path.join(racine, x) for x in dossiers + fichiers]:
                os.chown(n, u.pw_uid, u.pw_gid)
    except KeyError:
        pass
    with open(marqueur, 'w') as f:
        f.write(json.dumps({'ovf': sorted(k for k in p if k != 'kbmc.admin_password')}) + '\n')
    for m in messages:
        print(m, file=sys.stderr)
    return 0
