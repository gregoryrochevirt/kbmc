"""CLI des BMC simulées de la famille Lenovo (XClarity Controller, XClarity Controller 2, IMM2), servie dans leur
shell SSH avec l'invite « system> ».

Commandes (sous-ensemble de la CLI documentée par Lenovo) : power, reset, identify, syshealth, vpd, users, ifconfig,
readlog, clearlog, temps, fans, volts, rdmount (montage d'une image distante sur le lecteur de la VM), pxeboot,
asu (attributs UEFI du modèle commun), console 1 (console série de la VM, sortie par Échap puis « ( »), help, exit.
"""
from __future__ import annotations

import shlex
import time

from .engine import ErreurBmc

INVITE = 'system> '
SERIE = ('console',)
ECHAP = b'\x1b('
ROLES = {'Administrator': 3, 'Operator': 2, 'ReadOnly': 1, 'None': 0}
LECTURE = ('help', 'vpd', 'syshealth', 'users', 'ifconfig', 'readlog', 'temps', 'fans', 'volts', 'exit')


def ok(txt: str = 'ok') -> tuple[str, int]:
    return txt.rstrip('\n') + '\n', 0


def err(txt: str) -> tuple[str, int]:
    return txt.rstrip('\n') + '\n', 1


def _power(sim, a, u):
    if not a or a[0] == 'state':
        etat = sim.alimentation()
        st = 'OS booted' if etat == 'On' else 'System power off/State unknown'
        return ok(f'Power: {"On" if etat == "On" else "Off"}\nState: {st}')
    o = a[0].lower()
    doux = '-s' in a[1:]
    if o == 'on':
        sim.reset('On', u)
    elif o == 'off':
        sim.reset('GracefulShutdown' if doux else 'ForceOff', u)
    elif o == 'cycle':
        sim.reset('GracefulRestart' if doux else 'PowerCycle', u)
    elif o == 'rp':
        if len(a) < 2 or a[1] not in ('alwayson', 'alwaysoff', 'restore'):
            return err('Invalid option. Usage: power rp <alwayson|alwaysoff|restore>')
        return ok()
    else:
        return err(f'Invalid option: {a[0]}. Usage: power on|off [-s]|cycle [-s]|state|rp')
    return ok()


def _reset(sim, a, u):
    sim.reset('GracefulRestart' if '-s' in a else 'ForceRestart', u)
    return ok()


def _identify(sim, a, u):
    if not a:
        return ok(f'Identify LED: {"On" if sim.etat.get("identify") else "Off"}')
    if a[0] != '-s' or len(a) < 2 or a[1] not in ('on', 'off', 'blink'):
        return err('Invalid option. Usage: identify -s <on|off|blink>')
    sim.etat['identify'] = a[1] != 'off'
    sim.sauver()
    return ok()


def _syshealth(sim, a, u):
    etat = sim.alimentation()
    return ok(f'Power     {"On" if etat == "On" else "Off"}\nState     '
              f'{"OS booted" if etat == "On" else "System power off/State unknown"}\nRestarts  1\n'
              f'No active events')


def _vpd(sim, a, u):
    L = sim.fam
    o = a[0] if a else 'sys'
    if o == 'sys':
        return ok(f'Machine Type-Model             Serial Number                  UUID\n'
                  f'--------------                 ---------                      ----\n'
                  f'{L.mtm(sim):<31}{sim.cfg.service_tag:<31}{sim.materiel()["uuid"].replace("-", "").upper()}')
    if o in ('bmc', 'imm'):
        b = L.version_bmc(sim)
        nom = 'IMM2' if sim.persona.id == 'imm2' else 'BMC'
        return ok(f'Type                 Status       Version      Build               ReleaseDate\n'
                  f'----                 ------       -------      -----               -----------\n'
                  f'{nom} (Primary)        Active       {sim.cfg.firmware:<13}{b.split("-")[0]:<20}'
                  f'{time.strftime("%Y/%m/%d")}\n'
                  f'{nom} (Backup)         Inactive     {sim.cfg.firmware:<13}{b.split("-")[0]:<20}'
                  f'{time.strftime("%Y/%m/%d")}')
    if o == 'uefi':
        v = L.version_uefi(sim)
        return ok(f'Type                 Status       Version      Build               ReleaseDate\n'
                  f'----                 ------       -------      -----               -----------\n'
                  f'UEFI (Primary)       Active       {sim.cfg.bios_version:<13}{v.split("-")[0]:<20}'
                  f'{time.strftime("%Y/%m/%d")}')
    if o == 'fw':
        return ok('\n'.join(_vpd(sim, [x], u)[0].rstrip('\n') for x in ('bmc', 'uefi')))
    return err('Invalid option. Usage: vpd <sys|bmc|uefi|fw>')


def _users(sim, a, u):
    lo, hi = sim.persona.slots
    lignes = ['Account  Login ID                         Advanced Attribute Role         Password Expires',
              '-------  --------                         ------------------ ----         ----------------']
    for n in range(lo, hi + 1):
        c = next((x for x in sim.cfg.accounts if x.slot == n), None)
        if c:
            lignes.append(f'{n:<9}{c.username:<33}{"Native":<19}{c.role:<13}Password doesn\'t expire')
    return ok('\n'.join(lignes))


def _ifconfig(sim, a, u):
    c = sim.cfg.network
    ip, _, pref = c.address.partition('/')
    from ipaddress import IPv4Network
    m = str(IPv4Network(f'0.0.0.0/{pref or 24}').netmask)
    mac = sim.fam.attributs_bmc(sim)['mac']
    return ok(f'-state : enabled\n-c : static\n-i : {ip}\n-g : {c.gateway or "0.0.0.0"}\n-s : {m}\n'
              f'-n : {c.hostname}\n-r : auto\n-d : auto\n-m : 1500\n-b : {mac}\n-l : {mac}')


def _readlog(sim, a, u):
    n = 5
    if '-c' in a:
        try:
            n = int(a[a.index('-c') + 1])
        except (ValueError, IndexError):
            return err('Invalid option. Usage: readlog [-a] [-c <count>]')
    if '-a' in a:
        n = 1000
    e = sim.entrees('sel', n) + sim.entrees('lc', n)
    e = sorted(e, key=lambda x: -x['ts'])[:n]
    if not e:
        return ok('No log entries')
    return ok('\n'.join(f'{i + 1:<4}{"I" if x["severite"] == "Informational" else "W":<3}'
                        f'{"SERVPROC":<10}{time.strftime("%m/%d/%y %H:%M:%S", time.localtime(x["ts"])):<19}'
                        f'{x["message"]}' for i, x in enumerate(e)))


def _clearlog(sim, a, u):
    sim.effacer_sel(u)
    return ok()


def _temps(sim, a, u):
    on = sim.alimentation() == 'On'
    val = [('Ambient Temp', 23), ('CPU1 Temp', 42), ('CPU2 Temp', 41), ('PCH Temp', 46)]
    return ok('Temperatures are displayed in degrees Celsius/Fahrenheit\n'
              + '\n'.join(f'{n:<24}{(v if on else 18):>3}/{round((v if on else 18) * 9 / 5 + 32):<4}'
                          for n, v in val))


def _fans(sim, a, u):
    on = sim.alimentation() == 'On'
    return ok('\n'.join(f'Fan {i} Tach{"":<12}{(27 + i % 3) if on else 0}%' for i in range(1, 7)))


def _volts(sim, a, u):
    return ok('SysBrd 12V    12.10\nSysBrd 5V      5.02\nSysBrd 3.3V    3.32\nCMOS Battery   3.05')


def _rdmount(sim, a, u):
    """XCC : rdmount -map -t <samba|nfs|http|sftp|ftp> [-ro|-rw] [-u] [-p] -l <url> | -maplist | -unmap <id> ;
    IMM2 : rdmount -r -t <samba|nfs> [-ro] [-u] [-p] -l <url> | -q | -d <id> (forme historique)."""
    if not a:
        return err('Usage: rdmount -map -t <samba|nfs|http|sftp|ftp> -l <url> [-u <user>] [-p <password>] | '
                   '-maplist | -unmap <id>')
    opts, i = {}, 0
    while i < len(a):
        if a[i] in ('-t', '-u', '-p', '-l', '-o', '-d', '-unmap') and i + 1 < len(a):
            opts[a[i]] = a[i + 1]
            i += 2
        else:
            opts[a[i]] = True
            i += 1
    m = sim.media('1')
    if '-maplist' in opts or '-q' in opts:
        if not m['inserted']:
            return ok('No image mounted')
        return ok(f'1  {m["image"]}  {"Mounted" if m["etat"] == "connecte" else m["etat"]}')
    if '-unmap' in opts or ('-d' in opts and '-r' in opts) or '-unmount' in opts:
        sim.ejecter('1', u)
        return ok()
    if '-map' in opts or '-r' in opts:
        url = opts.get('-l')
        if not url:
            return err('The -l <url> option is required.')
        t = str(opts.get('-t', '')).lower()
        if t == 'samba' and url.startswith('//') is False and not url.startswith('\\\\'):
            return err('Invalid location for samba: expected //server/share/path.')
        sim.inserer('1', url, str(opts.get('-u') or ''), str(opts.get('-p') or ''), '', u, attendre=True)
        return ok()
    if '-mount' in opts:
        return ok()
    return err('Invalid option.')


def _pxeboot(sim, a, u):
    if not a:
        b = sim.etat['boot']
        return ok(f'-en {1 if b["target"] == "Pxe" and b["enabled"] == "Once" else 0}')
    if a[0] != '-en' or len(a) < 2 or a[1] not in ('0', '1'):
        return err('Usage: pxeboot -en <0|1>')
    if a[1] == '1':
        sim.regler_demarrage('Pxe', 'Once', agent=u)
    elif sim.etat['boot']['target'] == 'Pxe':
        sim.regler_demarrage('None', 'Disabled', agent=u)
    return ok()


def _asu(sim, a, u):
    """asu show [<attribut>] | asu set <attribut> <valeur> — attributs UEFI « Groupe.Réglage » (point au lieu du
    souligné du nom Redfish) ; asu set BootOrder.BootOrder "CD/DVD Rom=…" règle l'ordre persistant."""
    if not a or a[0] not in ('show', 'set'):
        return err('Usage: asu show [<setting>] | asu set <setting> <value>')
    b = sim.bios()
    if a[0] == 'show':
        noms = [x.replace('_', '.', 1) for x in b]
        if len(a) > 1:
            k = a[1].replace('.', '_', 1)
            if k not in b:
                return err(f'Setting {a[1]} not found.')
            return ok(f'{a[1]}={b[k]}')
        return ok('\n'.join(f'{n}={b[k]}' for n, k in zip(noms, b)))
    if len(a) < 3:
        return err('Usage: asu set <setting> <value>')
    if a[1] == 'BootOrder.BootOrder':
        premier = a[2].split('=')[0].strip().lower()
        cible = {'cd/dvd rom': 'Cd', 'hard disk 0': 'Hdd', 'network': 'Pxe', 'pxe network': 'Pxe'}.get(premier)
        if cible is None:
            return err(f'Invalid boot device: {premier}.')
        sim.regler_demarrage(cible, 'Continuous', agent=u)
        return ok()
    sim.regler_bios({a[1].replace('.', '_', 1): a[2]}, u)
    return ok('Command completed successfully. The new value is applied at the next server restart.')


AIDE = """Commands (type a command followed by -h for its options):
  power on|off [-s]|cycle [-s]|state|rp   server power control
  reset [-s]                              restart the server
  identify [-s on|off|blink]              location LED
  syshealth summary                       server health
  vpd sys|bmc|uefi|fw                     vital product data
  users                                   local accounts
  ifconfig eth0                           BMC network settings
  readlog [-a] [-c <count>] | clearlog    event log
  temps | fans | volts                    sensors
  rdmount -map -t <samba|nfs|http|sftp|ftp> -l <url> [-u <user>] [-p <password>] | -maplist | -unmap <id>
  pxeboot -en <0|1>                       PXE boot at the next restart
  asu show [<setting>] | asu set <setting> <value>
  console 1                               serial console of the server (ESC ( to return)
  exit
"""

COMMANDES = {'power': _power, 'reset': _reset, 'identify': _identify, 'syshealth': _syshealth, 'vpd': _vpd,
             'users': _users, 'ifconfig': _ifconfig, 'readlog': _readlog, 'clearlog': _clearlog, 'temps': _temps,
             'fans': _fans, 'volts': _volts, 'rdmount': _rdmount, 'pxeboot': _pxeboot, 'asu': _asu}


def executer(sim, ligne: str, utilisateur: str, role: str, etat=None) -> tuple[str, int]:
    try:
        a = shlex.split(ligne)
    except ValueError as e:
        return err(f'Syntax error: {e}')
    if not a:
        return '', 0
    cmd, reste = a[0].lower(), a[1:]
    if cmd in ('help', '?'):
        return ok(AIDE)
    f = COMMANDES.get(cmd)
    if f is None:
        return err(f'Command not recognized: {a[0]}. Type "help" for a list of commands.')
    if '-h' in reste:
        return ok(AIDE)
    lecture = cmd in LECTURE or (cmd in ('power', 'identify', 'pxeboot') and (not reste or reste[0] == 'state')) or \
        (cmd == 'rdmount' and reste[:1] in (['-maplist'], ['-q'])) or (cmd == 'asu' and reste[:1] == ['show'])
    if not lecture and ROLES.get(role, 0) < 2:
        return err('Insufficient privilege to perform this command.')
    try:
        return f(sim, reste, utilisateur)
    except ErreurBmc as e:
        return err(e.message)


def implemente(sortie: str) -> bool:
    return not sortie.startswith('Command not recognized')


def banniere(sim) -> str:
    return ''
