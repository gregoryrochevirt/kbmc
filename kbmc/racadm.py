"""Interpréteur racadm (sous-ensemble) de la BMC simulée, servi dans son shell SSH.

Commandes : getsysinfo, getversion, getractime, serveraction, remoteimage, get, set, jobqueue (view / create /
delete), getsel, clrsel, lclog view, license view, racreset, help. Les attributs racadm « iDRAC.Groupe.Attribut »
et « BIOS.Groupe.Attribut » sont ceux du modèle commun (mêmes valeurs que Redfish et l'interface web).
"""
from __future__ import annotations

import shlex
import time

from .engine import ErreurBmc
from .personas import dell as P

ROLES = {'Administrator': 3, 'Operator': 2, 'ReadOnly': 1, 'None': 0}

AIDE = """racadm (kbmc) — commandes disponibles :
  getsysinfo [-d] [-s] [-4]          informations de la BMC et du système
  getversion                         versions des micrologiciels
  getractime                         date et heure de la BMC
  serveraction <action>              powerup | powerdown | powercycle | hardreset | graceshutdown | powerstatus
  remoteimage -c [-u <utilisateur>] [-p <mot de passe>] -l <chemin>   connecter une image (HTTP(S), NFS, CIFS)
  remoteimage -d                     déconnecter l'image
  remoteimage -s                     état du partage d'image
  get <iDRAC.Groupe[.Attribut]> | <BIOS.Groupe[.Attribut]>
  set <iDRAC.Groupe.Attribut> <valeur> | <BIOS.Groupe.Attribut> <valeur>
  jobqueue view [-i <JID>]           file des tâches
  jobqueue create BIOS.Setup.1-1 [-r pwrcycle|graceful|forced]
  jobqueue delete -i <JID> | --all
  getsel [-i]                        journal des événements système
  clrsel                             effacer le journal des événements système
  lclog view [-n <nombre>]           journal du Lifecycle Controller
  license view                       licences
  racreset                           redémarrer la BMC
"""


class Sortie(Exception):
    pass


def executer(sim, ligne: str, utilisateur: str, role: str) -> tuple[str, int]:
    """Exécute une ligne racadm ; rend (texte, code de retour)."""
    try:
        args = shlex.split(ligne, posix=True)
    except ValueError as e:
        return f'ERROR: syntaxe : {e}\n', 1
    if args and args[0].lower() == 'racadm':
        args = args[1:]
    if not args:
        return AIDE, 0
    cmd, reste = args[0].lower(), args[1:]
    niveau = ROLES.get(role, 0)
    try:
        f = COMMANDES.get(cmd)
        if f is None:
            return (f'ERROR: Invalid subcommand specified: {cmd}.\nFor a list of subcommands, type "racadm help".\n', 1)
        lecture = cmd in ('getsysinfo', 'getversion', 'getractime', 'get', 'getsel', 'lclog', 'license', 'help',
                          'jobqueue') and not (cmd == 'jobqueue' and reste[:1] and reste[0] != 'view')
        if cmd == 'serveraction' and reste[:1] == ['powerstatus']:
            lecture = True
        if cmd == 'remoteimage' and reste[:1] == ['-s']:
            lecture = True
        if not lecture and niveau < 2:
            return 'ERROR: RAC0216: Insufficient user privileges to perform operation.\n', 1
        return f(sim, reste, utilisateur)
    except ErreurBmc as e:
        code = e.msgid.rsplit('.', 1)[-1]
        return f'ERROR: {code}: {e.message}\n', 1


def _getsysinfo(sim, a, u):
    import ipaddress
    c = sim.cfg
    hw = sim.materiel()
    ip = ipaddress.ip_interface(c.network.address)
    lignes = ['RAC Information:',
              f'RAC Date/Time           = {time.strftime("%a %b %d %Y %H:%M:%S")}', '',
              f'Firmware Version        = {c.firmware}', 'Firmware Build          = 00',
              f'Last Firmware Update    = {time.strftime("%m/%d/%Y %H:%M:%S")}', 'Hardware Version        = 0.01',
              f'MAC Address             = {P.mac_bmc(sim).upper()}', '', 'Common settings:',
              'Register DNS RAC Name   = Disabled', f'DNS RAC Name            = {c.network.hostname}',
              'Current DNS Domain      = ', 'Domain Name from DHCP   = Disabled', '', 'IPv4 settings:',
              'Enabled                 = 1', f'Current IP Address      = {ip.ip}',
              f'Current IP Gateway      = {c.network.gateway or "0.0.0.0"}', f'Current IP Netmask      = {ip.netmask}',
              'DHCP Enabled            = 0', 'Current DNS Server 1    = 0.0.0.0', 'Current DNS Server 2    = 0.0.0.0',
              'DNS Servers from DHCP   = Disabled', '', 'System Information:',
              f'System Model            = {c.model}', 'System Revision         = I',
              f'System BIOS Version     = {c.bios_version}', f'Service Tag             = {c.service_tag}',
              f'Express Svc Code        = {int(c.service_tag, 36)}', 'Host Name               = ',
              'OS Name                 = ', 'OS Version              = ',
              f'Power Status            = {sim.alimentation().upper()}', 'Fresh Air Capable       = No', '',
              'Embedded NIC MAC Addresses:']
    for i, n in enumerate(hw['cartes']):
        lignes.append(f'NIC.Integrated.1-{i + 1}-1   Ethernet                = {n["mac"].upper()}')
    return '\n'.join(lignes) + '\n', 0


def _getversion(sim, a, u):
    m = P.modele(sim)
    return (f' Bios Version                     = {sim.cfg.bios_version}\n\n'
            f' iDRAC Version                    = {sim.cfg.firmware}\n\n'
            f' Lifecycle Controller Version     = {sim.cfg.firmware}\n\n'
            f' CPLD Version                     = {m["cpld"]}\n'), 0


def _getractime(sim, a, u):
    return time.strftime('%a %b %d %H:%M:%S %Y') + '\n', 0


def _serveraction(sim, a, u):
    if not a:
        return 'ERROR: Invalid syntax. serveraction <powerup|powerdown|powercycle|hardreset|graceshutdown|powerstatus>\n', 1
    act = a[0].lower()
    if act == 'powerstatus':
        return f'Server power status: {sim.alimentation().upper()}\n', 0
    t = {'powerup': 'On', 'powerdown': 'ForceOff', 'powercycle': 'PowerCycle', 'hardreset': 'ForceRestart',
         'graceshutdown': 'GracefulShutdown', 'nmi': 'Nmi'}.get(act)
    if t is None:
        return f'ERROR: Invalid action specified: {act}\n', 1
    sim.reset(t, u)
    return 'Server power operation successful\n', 0


def _remoteimage(sim, a, u):
    if not a:
        return 'ERROR: Invalid syntax. remoteimage -c|-d|-s\n', 1
    opts = {}
    i = 0
    while i < len(a):
        o = a[i]
        if o in ('-u', '-p', '-l') and i + 1 < len(a):
            opts[o] = a[i + 1]
            i += 2
        else:
            opts[o] = True
            i += 1
    if '-s' in opts:
        m = sim.media('1')
        if m['inserted']:
            return (f'Remote File Share is Enabled\nUserName {m["user"] or ""}\nPassword \n'
                    f'ShareName {m["image"]}\n'), 0
        return 'Remote File Share is Disabled\nUserName \nPassword \nShareName \n', 0
    if '-d' in opts:
        sim.ejecter('1', u)
        return ('Disable Remote File Started. Please check status using -s\noption to know Remote File Share is '
                'ENABLED or DISABLED.\n'), 0
    if '-c' in opts:
        if '-l' not in opts:
            return 'ERROR: Invalid syntax. The -l <image path> option is required with -c.\n', 1
        util, dom = opts.get('-u', ''), ''
        if '\\' in util:
            dom, util = util.split('\\', 1)
        elif '@' in util:
            util, dom = util.split('@', 1)
        sim.inserer('1', opts['-l'], util, opts.get('-p', ''), dom, u, attendre=True)
        return 'Remote Image is now Configured\n', 0
    return 'ERROR: Invalid syntax. remoteimage -c|-d|-s\n', 1


def _cle_idrac(nom: str) -> tuple[str, str | None]:
    """« iDRAC.ServerBoot.FirstBootDevice » → (« ServerBoot.1 », « FirstBootDevice ») ; index facultatif."""
    p = nom.split('.')[1:]
    if not p:
        raise ErreurBmc('Invalid object name specified.', 'IDRAC.2.9.RAC1016', 400)
    if len(p) >= 2 and p[1].isdigit():
        grp, att = f'{p[0]}.{p[1]}', (p[2] if len(p) > 2 else None)
    else:
        grp, att = f'{p[0]}.1', (p[1] if len(p) > 1 else None)
    return grp, att


def _get(sim, a, u):
    if not a:
        return 'ERROR: Invalid syntax. get <objet>\n', 1
    nom = a[0]
    if nom.lower().startswith('idrac.'):
        grp, att = _cle_idrac(nom)
        attrs = sim.attributs()
        cles = [k for k in attrs if k.lower().startswith(grp.lower() + '.')]
        if not cles:
            raise ErreurBmc(f'Invalid object name specified: {nom}', 'IDRAC.2.9.RAC1016', 400)
        if att:
            cles = [k for k in cles if k.split('.')[2].lower() == att.lower()]
            if not cles:
                raise ErreurBmc(f'Invalid object name specified: {nom}', 'IDRAC.2.9.RAC1016', 400)
        vrai_grp = cles[0].rsplit('.', 1)[0]
        lignes = [f'[Key=iDRAC.Embedded.1#{vrai_grp}]']
        for k in cles:
            v = attrs[k]
            if 'Password' in k:
                v = '******** (Write-Only)'
            lignes.append(f'{k.split(".")[2]}={v}')
        return '\n'.join(lignes) + '\n', 0
    if nom.lower().startswith('bios.'):
        p = nom.split('.')[1:]
        b = sim.bios()
        b.update(P.bios_informations(sim))
        grp = p[0] if p else ''
        cles = [k for k, r in P.BIOS_REGISTRE.items() if r['groupe'].lower() == grp.lower()]
        if not cles:
            raise ErreurBmc(f'Invalid object name specified: {nom}', 'IDRAC.2.9.RAC1016', 400)
        if len(p) > 1:
            cles = [k for k in cles if k.lower() == p[1].lower()]
            if not cles:
                raise ErreurBmc(f'Invalid object name specified: {nom}', 'IDRAC.2.9.RAC1016', 400)
        attente = sim.etat['bios_pending']
        lignes = [f'[Key=BIOS.Setup.1-1#{P.BIOS_REGISTRE[cles[0]]["groupe"]}]']
        for k in cles:
            v = b.get(k, '')
            lignes.append(f'{k}={v}' + (f' (Pending Value={attente[k]})' if k in attente else ''))
        return '\n'.join(lignes) + '\n', 0
    raise ErreurBmc(f'Invalid object name specified: {nom}', 'IDRAC.2.9.RAC1016', 400)


def _set(sim, a, u):
    if len(a) < 2:
        return 'ERROR: Invalid syntax. set <objet> <valeur>\n', 1
    nom, val = a[0], ' '.join(a[1:])
    if nom.lower().startswith('idrac.'):
        grp, att = _cle_idrac(nom)
        if not att:
            return 'ERROR: RAC1016: Invalid object name specified.\n', 1
        attrs = sim.attributs()
        cle = next((k for k in attrs if k.lower() == f'{grp}.{att}'.lower()), None)
        if cle is None:
            raise ErreurBmc(f'Invalid object name specified: {nom}', 'IDRAC.2.9.RAC1016', 400)
        sim.attr_set(cle, val, u)
        return 'Object value modified successfully\n', 0
    if nom.lower().startswith('bios.'):
        p = nom.split('.')[1:]
        if len(p) < 2:
            return 'ERROR: RAC1016: Invalid object name specified.\n', 1
        cle = next((k for k, r in P.BIOS_REGISTRE.items() if k.lower() == p[1].lower()
                    and r['groupe'].lower() == p[0].lower()), None)
        if cle is None:
            raise ErreurBmc(f'Invalid object name specified: {nom}', 'IDRAC.2.9.RAC1016', 400)
        r = P.BIOS_REGISTRE[cle]
        val = next((x for x in r.get('valeurs', []) if x.lower() == val.lower()), val)
        sim.regler_bios({cle: val}, u)
        return (f'[Key=BIOS.Setup.1-1#{r["groupe"]}]\nRAC1017: Successfully modified the object value and the '
                'change is in pending state.\n         Create a configuration job (racadm jobqueue create '
                'BIOS.Setup.1-1) and reboot the server to apply it.\n'), 0
    raise ErreurBmc(f'Invalid object name specified: {nom}', 'IDRAC.2.9.RAC1016', 400)


def _jobqueue(sim, a, u):
    if not a or a[0] == 'view':
        jobs = sim.jobs()
        if '-i' in a:
            jid = a[a.index('-i') + 1] if a.index('-i') + 1 < len(a) else ''
            jobs = [sim.job(jid)]
        lignes = ['---------------------------- JOB QUEUE ----------------------------']
        for j in jobs:
            lignes += [f'[Job ID={j["Id"]}]', f'Job Name={j["Name"]}', f'Status={j["JobState"]}',
                       f'Start Time=[{j["StartTime"]}]', 'Expiration Time=[TIME_NA]',
                       f'Message=[{j.get("MessageId", "")}: {j["Message"]}]',
                       f'Percent Complete=[{j["PercentComplete"]}]',
                       '-------------------------------------------------------------------']
        return '\n'.join(lignes) + '\n', 0
    if a[0] == 'create':
        if len(a) < 2 or a[1] != 'BIOS.Setup.1-1':
            return 'ERROR: SUP0108: Invalid FQDD specified (BIOS.Setup.1-1 attendu).\n', 1
        if not sim.etat['bios_pending']:
            return 'ERROR: SUP0130: No pending data present to create a Configuration job.\n', 1
        j = sim.creer_job('Configure: BIOS.Setup.1-1', 'BIOSConfiguration',
                          cible=f'{P.SYS}/Bios/Settings')
        sortie = (f'RAC1024: Successfully scheduled a job.\nVerify the job status using the "racadm jobqueue view -i '
                  f'{j["Id"]}" command.\nCommit JID = {j["Id"]}\n')
        if '-r' in a:
            mode = a[a.index('-r') + 1] if a.index('-r') + 1 < len(a) else 'pwrcycle'
            t = {'pwrcycle': 'PowerCycle', 'graceful': 'GracefulRestart', 'forced': 'ForceRestart'}.get(mode,
                                                                                                         'PowerCycle')
            if sim.alimentation() == 'On':
                sim.reset(t, u)
            else:
                sim.appliquer_bios_en_attente()
                sim.avancer_jobs()
            sortie += f'Reboot JID = RID_{j["Id"][4:]}\n'
        return sortie, 0
    if a[0] == 'delete':
        if '--all' in a or '-i' in a and 'JID_CLEARALL' in a:
            sim.supprimer_job('JID_CLEARALL', u)
            return 'RAC1032: Successfully deleted the job.\n', 0
        if '-i' in a and a.index('-i') + 1 < len(a):
            sim.supprimer_job(a[a.index('-i') + 1], u)
            return 'RAC1032: Successfully deleted the job.\n', 0
        return 'ERROR: Invalid syntax. jobqueue delete -i <JID> | --all\n', 1
    return 'ERROR: Invalid syntax. jobqueue view|create|delete\n', 1


def _getsel(sim, a, u):
    ent = sim.entrees('sel', 1024)
    if '-i' in a:
        return f'Total Records: {len(ent)}\n', 0
    lignes = []
    for e in reversed(ent):
        lignes += [f'Record:      {e["id"]}', f'Date/Time:   {time.strftime("%m/%d/%Y %H:%M:%S", time.localtime(e["ts"]))}',
                   'Source:      system', f'Severity:    {"Ok" if e["severite"] == "Informational" else e["severite"]}',
                   f'Description: {e["message"]}',
                   '-------------------------------------------------------------------------------']
    return ('\n'.join(lignes) + '\n') if lignes else 'Total Records: 0\n', 0


def _clrsel(sim, a, u):
    sim.effacer_sel(u)
    return 'The SEL was cleared successfully.\n', 0


def _lclog(sim, a, u):
    if not a or a[0] != 'view':
        return 'ERROR: Invalid syntax. lclog view [-n <nombre>]\n', 1
    n = 20
    if '-n' in a:
        try:
            n = int(a[a.index('-n') + 1])
        except (ValueError, IndexError):
            return 'ERROR: -n : nombre attendu\n', 1
    lignes = []
    for e in sim.entrees('lc', n):
        lignes += [f'SeqNumber       = {e["id"]}', f'Message ID      = {e["msgid"]}', f'Category        = {e["categorie"]}',
                   f'AgentID         = {"RACLOG" if not e["agent"] else "iDRAC"}',
                   f'Severity        = {e["severite"]}',
                   f'Timestamp       = {time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(e["ts"]))}',
                   f'Message         = {e["message"]}', '-' * 79]
    return '\n'.join(lignes) + '\n', 0


def _license(sim, a, u):
    if not a or a[0] != 'view':
        return 'ERROR: Invalid syntax. license view\n', 1
    lic = P.licences(sim)[sim.cfg.license]
    if not lic:
        return f'iDRAC.Embedded.1\n   No licenses installed ({sim.persona.variante["lic_prefixe"]} Basic).\n', 0
    return (f'iDRAC.Embedded.1\n   Status               = OK\n   Device               = iDRAC.Embedded.1\n'
            f'   Device Description   = iDRAC\n   Unique Identifier    = {sim.cfg.service_tag}\n'
            f'      License #1\n         Status            = OK\n         Transaction ID    = '
            f'{sim.cfg.service_tag}_{lic[1]}\n         License Description = {lic[0]}\n'
            f'         License Type      = PERPETUAL\n         Entitlement ID    = {sim.cfg.service_tag}_{lic[1]}\n'
            f'         License Bound     = {sim.cfg.service_tag}\n         Expiration        = Not Applicable\n'), 0


def _racreset(sim, a, u):
    sim.lc('RAC0182', 'The iDRAC firmware was rebooted (simulated: the service stays available).', agent=u)
    return 'RAC1050: Successfully initiated the BMC reset (simulated, the session stays open).\n', 0


def _help(sim, a, u):
    return AIDE, 0


COMMANDES = {'getsysinfo': _getsysinfo, 'getversion': _getversion, 'getractime': _getractime,
             'serveraction': _serveraction, 'remoteimage': _remoteimage, 'get': _get, 'set': _set,
             'jobqueue': _jobqueue, 'getsel': _getsel, 'clrsel': _clrsel, 'lclog': _lclog, 'license': _license,
             'racreset': _racreset, 'help': _help}
