"""CLI SMASH CLP (DMTF DSP0214) des BMC simulées de la famille HPE (iLO 5 / 6 / 7), servie dans leur shell SSH
avec l'invite « </>hpiLO-> ».

Cibles : /system1 (serveur, alimentation, journal IML /system1/log1, ordre de démarrage /system1/bootconfig1),
/map1 (BMC : firmware1, journal IEL log1, comptes accounts1, réseau enetport1, média virtuel oemHPE_vm1/cddr1).
Verbes : show, cd, set, start, stop, reset, help, version, exit. Commandes propres à iLO : power, vm, uid, vsp
(console série de la VM, sortie par Échap puis « ( »). Les sorties reprennent l'en-tête « status= / status_tag= ».
"""
from __future__ import annotations

import shlex
import time

from .engine import ErreurBmc

INVITE = '</>hpiLO-> '
SERIE = ('vsp',)
ECHAP = b'\x1b('
ROLES = {'Administrator': 3, 'Operator': 2, 'ReadOnly': 1, 'None': 0}


def entete(statut: int = 0, tag: str = 'COMMAND COMPLETED', erreur: str = '') -> str:
    s = f'\nstatus={statut}\nstatus_tag={tag}\n'
    if erreur:
        s += f'error_tag={erreur}\n'
    return s + time.strftime('%a %b %d %H:%M:%S %Y') + '\n\n'


def echec(message: str, tag: str = 'COMMAND PROCESSING FAILED', erreur: str = 'COMMAND ERROR-UNSPECIFIED',
          statut: int = 2) -> tuple[str, int]:
    return entete(statut, tag, erreur) + message.rstrip('\n') + '\n\n', 1


def bloc(cible: str, cibles=(), proprietes=(), verbes='cd version exit show') -> str:
    s = f'{cible}\n  Targets\n'
    s += ''.join(f'    {c}\n' for c in cibles)
    s += '  Properties\n' + ''.join(f'    {k}={v}\n' for k, v in proprietes)
    return s + f'  Verbs\n    {verbes}\n\n'


class Etat:
    """Répertoire courant de la session (verbe cd)."""
    def __init__(self):
        self.cwd = '/'


def _chemin(etat: Etat, c: str | None) -> str:
    if not c:
        return etat.cwd
    if not c.startswith('/'):
        c = (etat.cwd.rstrip('/') + '/' + c)
    parts = []
    for p in c.split('/'):
        if p in ('', '.'):
            continue
        if p == '..':
            parts and parts.pop()
        else:
            parts.append(p.lower())
    return '/' + '/'.join(parts)


# ---------------------------------------------------------------- cibles
def _cibles(sim) -> dict:
    """chemin → fonction rendant (cibles, propriétés, verbes)."""
    def system1():
        hw = sim.materiel()
        return (['firmware1', 'bootconfig1', 'log1', 'led1', 'cpu1', 'memory1', 'oemHPE_power1'],
                [('name', 'Hewlett Packard Enterprise ' + sim.cfg.model), ('number', sim.cfg.service_tag),
                 ('oemHPE_server_name', sim.cfg.network.hostname), ('enabled_state', 'enabled'),
                 ('oemHPE_powerstate', 'On' if sim.alimentation() == 'On' else 'Off'),
                 ('processor_number', str(max(1, hw['vcpu'] // max(1, hw['coeurs_par_socket'])))),
                 ('pstate', 'Off' if sim.alimentation() != 'On' else 'On'), ('UUID', hw['uuid'])],
                'cd version exit show reset start stop set')

    def led():
        return [], [('enabled_state', 'enabled' if sim.etat.get('identify') else 'disabled')], \
            'cd version exit show start stop'

    def cpu():
        hw = sim.materiel()
        return [], [('name', sim.fam.modele(sim)['cpu']), ('status', 'OK'),
                    ('number_cores', str(hw['vcpu'])), ('number_logical_processors', str(hw['vcpu']))], \
            'cd version exit show'

    def memoire():
        hw = sim.materiel()
        return [], [('size', f"{hw['memoire_mo']} MB"), ('status', 'OK')], 'cd version exit show'

    def puissance():
        on = sim.alimentation() == 'On'
        return [], [('oemHPE_powerreg', 'dynamic'), ('oemHPE_pwrcap', '0'),
                    ('oemHPE_PresentPower', f"{186 if on else 12} Watts")], 'cd version exit show set'

    def source(n, nom):
        return lambda: ([], [('bootorder', str(n)), ('bootdevice', nom)], 'cd version exit show set')

    def compte(nom):
        a = next(x for x in sim.cfg.accounts if x.username == nom)
        return lambda: ([], [('username', a.username), ('group', 'admin,config,oemHPE_rc,oemHPE_power,oemHPE_vm'
                                                         if a.role == 'Administrator' else 'oemHPE_rc')],
                        'cd version exit show set delete')

    def firmware_sys():
        return [], [('version', sim.cfg.bios_version), ('date', '01/11/2026')], 'cd version exit show'

    def bootconfig():
        b = sim.etat['boot']
        return (['bootsource1', 'bootsource2', 'bootsource3'],
                [('oemHPE_bootmode', sim.mode_demarrage()),
                 ('oemHPE_onetimeboot', 'cdrom' if b['target'] == 'Cd' and b['enabled'] == 'Once' else 'none')],
                'cd version exit show set')

    def log(typ, nom):
        def f():
            e = sim.entrees(typ, 200)
            return ([f'record{x["id"]}' for x in e], [('name', nom), ('number', str(len(e)))],
                    'cd version exit show delete')
        return f

    def map1():
        return (['firmware1', 'accounts1', 'log1', 'enetport1', 'oemHPE_vm1', 'oemHPE_license1'],
                [('name', sim.persona.nom), ('license', sim.persona.licences[sim.cfg.license])],
                'cd version exit show reset')

    def firmware_mgr():
        return [], [('version', sim.cfg.firmware), ('date', time.strftime('%b %d %Y')), ('name', sim.persona.nom)], \
            'cd version exit show'

    def comptes():
        return ([f'{a.username}' for a in sim.cfg.accounts], [], 'cd version exit show create delete set')

    def reseau():
        c = sim.cfg.network
        ip, _, pref = c.address.partition('/')
        from ipaddress import IPv4Network
        masque = str(IPv4Network(f'0.0.0.0/{pref or 24}').netmask)
        a = sim.fam.attributs_bmc(sim)
        return (['lanendpt1'], [('MACAddress', a['mac']), ('Speed', '1000'), ('Duplex', 'Full'),
                                ('EnabledState', 'enabled')], 'cd version exit show set'), \
            ([], [('IPv4Address', ip), ('SubnetMask', masque), ('OemHPE_Gateway', c.gateway or ''),
                  ('HostName', c.hostname)], 'cd version exit show set')

    def vm():
        return ['floppydr1', 'cddr1'], [], 'cd version exit show'

    def cddr():
        m = sim.media('1')
        b = sim.etat['boot']
        boot = 'once' if b['target'] == 'Cd' and b['enabled'] == 'Once' else \
            'always' if b['target'] == 'Cd' and b['enabled'] == 'Continuous' else 'no_boot'
        return ([], [('oemHPE_image', m['image'] or 'None'), ('oemHPE_connect', 'Yes' if m['inserted'] else 'No'),
                     ('oemHPE_boot', boot), ('oemHPE_wp', 'Yes')], 'cd version exit show set')

    def floppy():
        return [], [('oemHPE_image', 'None'), ('oemHPE_connect', 'No'), ('oemHPE_boot', 'no_boot'),
                    ('oemHPE_wp', 'No')], 'cd version exit show set'

    def licence():
        return [], [('name', sim.persona.licences[sim.cfg.license]), ('key', sim.fam.cle_licence(sim)),
                    ('type', 'Perpetual')], 'cd version exit show set'

    t = {'/': lambda: (['system1', 'map1'], [], 'cd version exit show'), '/system1': system1,
            '/system1/firmware1': firmware_sys, '/system1/bootconfig1': bootconfig,
            '/system1/log1': log('sel', 'IML'), '/map1': map1, '/map1/firmware1': firmware_mgr,
            '/map1/accounts1': comptes, '/map1/log1': log('lc', 'IEL'), '/map1/enetport1': lambda: reseau()[0],
            '/map1/enetport1/lanendpt1': lambda: reseau()[1], '/map1/oemhpe_vm1': vm, '/map1/oemhpe_vm1/cddr1': cddr,
            '/map1/oemhpe_vm1/floppydr1': floppy, '/map1/oemhpe_license1': licence,
            '/system1/led1': led, '/system1/cpu1': cpu, '/system1/memory1': memoire,
            '/system1/oemhpe_power1': puissance}
    for n, nom in enumerate(('Hard Disk', 'CD/DVD Drive', 'Network Device'), 1):
        t[f'/system1/bootconfig1/bootsource{n}'] = source(n, nom)
    for a in sim.cfg.accounts:
        t[f'/map1/accounts1/{a.username.lower()}'] = compte(a.username)
    return t


def _vrai_nom(sim, p: str) -> str:
    """Chemin affiché avec la casse des cibles iLO (oemHPE_vm1…)."""
    return p.replace('oemhpe_', 'oemHPE_')


def _show(sim, etat, a):
    cible = next((x for x in a if not x.startswith('-')), None)
    prop = None
    p = _chemin(etat, cible)
    t = _cibles(sim)
    if p not in t:
        base, _, prop = p.rpartition('/')
        rec = None
        if prop.startswith('record') and base in ('/system1/log1', '/map1/log1'):
            rec = prop[6:]
        if rec is not None:
            typ = 'sel' if base.startswith('/system1') else 'lc'
            for e in sim.entrees(typ, 5000):
                if str(e['id']) == rec:
                    return entete() + bloc(_vrai_nom(sim, p), [], [
                        ('number', str(e['id'])), ('severity', e['severite']),
                        ('date', time.strftime('%m/%d/%Y', time.localtime(e['ts']))),
                        ('time', time.strftime('%H:%M', time.localtime(e['ts']))),
                        ('description', e['message'])]), 0
            return echec(f'{p} does not exist.', 'COMMAND PROCESSING FAILED', 'COMMAND ERROR-UNSPECIFIED')
        if base in t and prop:
            cibles, props, _ = t[base]()
            v = next((vv for k, vv in props if k.lower() == prop), None)
            if v is not None:
                return entete() + f'{_vrai_nom(sim, base)}\n  Properties\n    {prop}={v}\n\n', 0
        return echec(f'Invalid property or target: {cible}.', 'COMMAND PROCESSING FAILED', 'COMMAND SYNTAX ERROR')
    cibles, props, verbes = t[p]()
    return entete() + bloc(_vrai_nom(sim, p), cibles, props, verbes), 0


def _set(sim, etat, a, u):
    affect = [x for x in a if '=' in x]
    cible = next((x for x in a if '=' not in x), None)
    p = _chemin(etat, cible)
    if not affect:
        return echec('No property specified.', erreur='COMMAND SYNTAX ERROR')
    for x in affect:
        k, _, v = x.partition('=')
        k = k.lower()
        if p == '/map1/oemhpe_vm1/cddr1' and k == 'oemhpe_image':
            sim.inserer('1', v, '', '', '', u, attendre=True)
        elif p == '/map1/oemhpe_vm1/cddr1' and k == 'oemhpe_boot':
            _boot_cd(sim, v, u)
        elif p == '/map1/oemhpe_vm1/cddr1' and k == 'oemhpe_connect':
            if v.lower() in ('no', 'disconnect'):
                sim.ejecter('1', u)
        elif p == '/system1/bootconfig1' and k == 'oemhpe_onetimeboot':
            cible_b = {'cdrom': 'Cd', 'none': 'None', 'pxe': 'Pxe', 'hdd': 'Hdd', 'usb': 'Cd',
                       'rbsu': 'BiosSetup'}.get(v.lower())
            if cible_b is None:
                return echec(f'Invalid value: {v}.', erreur='COMMAND SYNTAX ERROR')
            sim.regler_demarrage(cible_b, 'Disabled' if cible_b == 'None' else 'Once', agent=u)
        else:
            return echec(f'The property {k} of {_vrai_nom(sim, p)} cannot be set.', erreur='COMMAND SYNTAX ERROR')
    return entete(), 0


def _boot_cd(sim, v, u):
    v = v.lower()
    if v in ('once', 'boot_once'):
        sim.regler_demarrage('Cd', 'Once', agent=u)
    elif v in ('always', 'boot_always'):
        sim.regler_demarrage('Cd', 'Continuous', agent=u)
    elif v in ('no_boot', 'none'):
        if sim.etat['boot']['target'] == 'Cd':
            sim.regler_demarrage('None', 'Disabled', agent=u)
    else:
        raise ErreurBmc(f'Invalid value: {v}.', 'iLO.2.15.InvalidValue', 400)


def _power(sim, a, u):
    if not a:
        return entete() + f'power: server power is currently: {"On" if sim.alimentation() == "On" else "Off"}\n\n', 0
    x = [y.lower() for y in a]
    if x[0] == 'on':
        sim.reset('On', u)
        msg = 'Server powering on .......'
    elif x[0] == 'off':
        sim.reset('ForceOff' if 'hard' in x[1:] else 'GracefulShutdown', u)
        msg = 'Server powering off .......'
    elif x[0] == 'reset':
        sim.reset('ForceRestart', u)
        msg = 'Server resetting .......'
    elif x[0] == 'warm':
        sim.reset('GracefulRestart', u)
        msg = 'Server warm booting .......'
    else:
        return echec(f'Invalid option: {a[0]}.', erreur='COMMAND SYNTAX ERROR')
    return entete() + msg + '\n\n', 0


def _vm(sim, a, u):
    if len(a) < 2 or a[0].lower() not in ('cdrom', 'floppy', 'usbkey'):
        return echec('Usage: vm cdrom|floppy insert <url> | eject | get | set <option>', erreur='COMMAND SYNTAX ERROR')
    dev, op = a[0].lower(), a[1].lower()
    if dev != 'cdrom':
        return echec('The linked VM has no removable drive: only the CD/DVD-ROM device is available.')
    if op == 'insert':
        if len(a) < 3:
            return echec('Usage: vm cdrom insert <url>', erreur='COMMAND SYNTAX ERROR')
        sim.inserer('1', a[2], '', '', '', u, attendre=True)
    elif op == 'eject':
        sim.ejecter('1', u)
    elif op == 'get':
        m = sim.media('1')
        b = sim.etat['boot']
        boot = 'BOOT_ONCE' if b['target'] == 'Cd' and b['enabled'] == 'Once' else \
            'BOOT_ALWAYS' if b['target'] == 'Cd' and b['enabled'] == 'Continuous' else 'NO_BOOT'
        return entete() + (f'VM Applet = Disconnected\nBoot Option = {boot}\nWrite Protect = Yes\n'
                           f'Image Inserted = {"Connected" if m["inserted"] else "Not Connected"}\n'
                           f'Image URL = {m["image"] or ""}\n\n'), 0
    elif op == 'set' and len(a) >= 3:
        o = a[2].lower()
        if o in ('boot_once', 'boot_always', 'no_boot'):
            _boot_cd(sim, o, u)
        elif o == 'disconnect':
            sim.ejecter('1', u)
        elif o != 'connect':
            return echec(f'Invalid option: {a[2]}.', erreur='COMMAND SYNTAX ERROR')
    else:
        return echec('Usage: vm cdrom insert <url> | eject | get | set boot_once|boot_always|no_boot|connect|'
                     'disconnect', erreur='COMMAND SYNTAX ERROR')
    return entete(), 0


def _verbe_systeme(sim, verbe, a, u):
    force = any(x.lower() in ('-f', '-force', 'hard') for x in a)
    if verbe == 'start':
        sim.reset('On', u)
        msg = 'Server powering on .......'
    elif verbe == 'stop':
        sim.reset('ForceOff' if force else 'GracefulShutdown', u)
        msg = 'Server powering off .......'
    else:
        sim.reset('ForceRestart' if force or 'soft' not in [x.lower() for x in a] else 'GracefulRestart', u)
        msg = 'Server resetting .......'
    return entete() + msg + '\n\n', 0


AIDE = """DMTF SMASH CLP commands:
  cd [target]                     change the current target
  show [target] [property]        display targets, properties and verbs
  set [target] <property>=<value> change a property
  start | stop [-f] | reset [hard|soft] /system1
  help | version | exit

HPE CLI commands:
  power [on | off [hard] | reset | warm]
  vm cdrom insert <url> | eject | get | set boot_once|boot_always|no_boot|connect|disconnect
  uid [on | off]
  vsp                             Virtual Serial Port (press ESC ( to return to the CLI)
"""


def executer(sim, ligne: str, utilisateur: str, role: str, etat: Etat | None = None) -> tuple[str, int]:
    etat = etat or Etat()
    try:
        a = shlex.split(ligne)
    except ValueError as e:
        return echec(f'Syntax error: {e}', erreur='COMMAND SYNTAX ERROR')
    if not a:
        return '', 0
    cmd, reste = a[0].lower(), a[1:]
    niveau = ROLES.get(role, 0)
    lecture = cmd in ('show', 'cd', 'help', 'version', 'exit') or (cmd == 'power' and not reste) or \
        (cmd == 'vm' and reste[1:2] and reste[1].lower() == 'get') or (cmd == 'uid' and not reste)
    if not lecture and niveau < 2:
        return echec('Insufficient privilege for this operation.', erreur='COMMAND ERROR-UNSPECIFIED')
    try:
        if cmd == 'show':
            return _show(sim, etat, reste)
        if cmd == 'cd':
            p = _chemin(etat, reste[0] if reste else '/')
            if p not in _cibles(sim):
                return echec(f'Invalid target: {reste[0] if reste else "/"}.', erreur='COMMAND SYNTAX ERROR')
            etat.cwd = p
            return entete() + f'{_vrai_nom(sim, p)}\n\n', 0
        if cmd == 'set':
            return _set(sim, etat, reste, utilisateur)
        if cmd in ('start', 'stop', 'reset'):
            cible = _chemin(etat, next((x for x in reste if not x.startswith('-') and x.lower() not in
                                        ('hard', 'soft')), None))
            if cible == '/map1':
                if cmd == 'reset':
                    sim.lc('IEL0001', f'{sim.persona.nom} reset requested (simulated: the service stays available).',
                           agent=utilisateur)
                    return entete() + 'Resetting iLO.\n\n', 0
                return echec(f'The verb {cmd} is not supported on /map1.', erreur='COMMAND NOT RECOGNIZED')
            if cible == '/system1/led1' and cmd in ('start', 'stop'):
                sim.etat['identify'] = cmd == 'start'
                sim.sauver()
                return entete(), 0
            if cible != '/system1':
                return echec(f'The verb {cmd} is not supported on {cible}.', erreur='COMMAND NOT RECOGNIZED')
            return _verbe_systeme(sim, cmd, reste, utilisateur)
        if cmd == 'power':
            return _power(sim, reste, utilisateur)
        if cmd == 'vm':
            return _vm(sim, reste, utilisateur)
        if cmd == 'uid':
            if reste:
                sim.etat['identify'] = reste[0].lower() == 'on'
                sim.sauver()
                return entete(), 0
            return entete() + f'Current UID Status: {"On" if sim.etat.get("identify") else "Off"}\n\n', 0
        if cmd == 'help':
            return entete() + AIDE + '\n', 0
        if cmd == 'version':
            return entete() + f'SM-CLP Version 1.0\n{sim.persona.nom} {sim.cfg.firmware}\n\n', 0
        return echec(f'Invalid command - {a[0]}', 'COMMAND PROCESSING FAILED', 'COMMAND NOT RECOGNIZED')
    except ErreurBmc as e:
        return echec(e.message)


def implemente(sortie: str) -> bool:
    return 'COMMAND NOT RECOGNIZED' not in sortie


def banniere(sim) -> str:
    return (f'\nUser:{{0}} logged-in to {sim.cfg.network.hostname}({sim.ip} / FE80::)\n'
            f'{sim.persona.produit} Standard {sim.cfg.firmware} at {time.strftime("%b %d %Y")}\n'
            f'Server Name: {sim.cfg.network.hostname}\nServer Power: '
            f'{"On" if _alim(sim) == "On" else "Off"}\n\n')


def _alim(sim):
    try:
        return sim.alimentation()
    except ErreurBmc:
        return 'Off'
