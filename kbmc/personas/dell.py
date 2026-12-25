"""Famille Dell : iDRAC 8 (PowerEdge 13G, firmware 2.x), iDRAC 9 (15G / 16G, 4.x à 7.x), iDRAC 10 (17G, 1.x).

Données fonctionnelles seulement : identifiants Redfish (chemins, propriétés, identifiants de messages), noms
d'attributs et syntaxe racadm tels que décrits par la documentation publique de Dell. Aucun texte d'aide, registre
ou fichier livré par Dell n'est repris : les messages sont rédigés pour kbmc.

Chemins du média virtuel : firmware ≥ 6.00 sous Systems/System.Embedded.1/VirtualMedia/{1,2} ; firmware < 6.00
sous Managers/iDRAC.Embedded.1/VirtualMedia/{CD,RemovableDisk} (choisi selon la version simulée).
"""
from __future__ import annotations

import hashlib
import re

SYS = '/redfish/v1/Systems/System.Embedded.1'
MGR = '/redfish/v1/Managers/iDRAC.Embedded.1'
CHS = '/redfish/v1/Chassis/System.Embedded.1'
CTRL = 'RAID.Integrated.1-1'
ENCL = 'Enclosure.Internal.0-1:RAID.Integrated.1-1'
IANA_DELL = 674

MSG = {   # clé → (identifiant de message, texte, statut HTTP)
    'deja_on': ('IDRAC.2.9.PSU501', 'Server is already powered ON.', 409),
    'deja_off': ('IDRAC.2.9.PSU502', 'Server is already powered OFF.', 409),
    'eteint': ('IDRAC.2.9.PSU502', 'Server is powered OFF.', 409),
    'source_absente': ('IDRAC.2.9.SYS403', 'The boot source {0} is not available on this server.', 400),
    'licence': ('IDRAC.2.9.LIC501', 'Unable to perform the operation because the Virtual Media feature requires an '
                'iDRAC Enterprise or Datacenter license.', 400),
    'licence_console': ('IDRAC.2.9.LIC501', 'Unable to launch the Virtual Console because the feature requires an '
                        'iDRAC Enterprise or Datacenter license.', 400),
    'console_eteint': ('IDRAC.2.9.VRM0040', 'The Virtual Console is unavailable because the server is powered off.',
                       409),
    'media_connecte': ('IDRAC.2.9.VRM0012', 'Virtual Media is already connected.', 400),
    'media_absent': ('IDRAC.2.9.VRM0009', 'No Virtual Media devices are currently connected.', 400),
    'media_en_cours': ('IDRAC.2.9.VRM0013', 'Virtual Media connection is in progress; retry when it completes.', 409),
    'media_erreur': ('IDRAC.2.9.RAC0720', 'Unable to connect the remote file share.', 400),
    'media_format': ('IDRAC.2.9.VRM0011', 'Only .iso and .img images can be mapped.', 400),
    'job_absent': ('IDRAC.2.9.SUP011', 'The job {0} does not exist.', 404),
    'certificat': ('IDRAC.2.9.RAC0505', 'Certificate upload failed: {0}', 400),
    'compte_reserve': ('IDRAC.2.9.RAC0228', 'The account {0} is reserved and cannot be modified.', 400),
    'mdp_regle': ('IDRAC.2.9.RAC0921', 'The specified password does not meet the password requirements (1 to 20 '
                  'printable characters).', 400),
    'non_simule': ('IDRAC.2.9.SYS446', 'The operation is not available on this simulated server: {0}', 400),
}
MODE_ATTR = ('BootMode', 'Uefi', 'Bios')
SECURE_ATTR = ('SecureBoot', 'Enabled', 'Disabled')


def licences(sim) -> dict:
    """Licences Dell : identifiant → (description, préfixe d'Entitlement ID) ; None pour la licence de base."""
    v = sim.persona.variante['lic_prefixe']
    return {'basic': None, 'express': (f'{v} Express License', 'EXPR'),
            'enterprise': (f'{v} Enterprise License', 'ENTR'), 'datacenter': (f'{v} Datacenter License', 'DTCR')}


# Registre BIOS (sous-ensemble) : noms d'attributs, valeurs proposées ; BootMode et SecureBoot ont un effet réel.
BIOS_REGISTRE = {
    'BootMode': {'valeurs': ['Uefi', 'Bios'], 'nom': 'Boot Mode', 'groupe': 'BiosBootSettings'},
    'BootSeqRetry': {'valeurs': ['Enabled', 'Disabled'], 'nom': 'Boot Sequence Retry', 'groupe': 'BiosBootSettings'},
    'HddFailover': {'valeurs': ['Enabled', 'Disabled'], 'nom': 'Hard-Disk Failover', 'groupe': 'BiosBootSettings'},
    'GenericUsbBoot': {'valeurs': ['Enabled', 'Disabled'], 'nom': 'Generic USB Boot', 'groupe': 'BiosBootSettings'},
    'SecureBoot': {'valeurs': ['Enabled', 'Disabled'], 'nom': 'Secure Boot', 'groupe': 'SysSecurity'},
    'ProcVirtualization': {'valeurs': ['Enabled', 'Disabled'], 'nom': 'Virtualization Technology',
                           'groupe': 'ProcSettings'},
    'LogicalProc': {'valeurs': ['Enabled', 'Disabled'], 'nom': 'Logical Processor', 'groupe': 'ProcSettings'},
    'SysProfile': {'valeurs': ['PerfPerWattOptimizedDapc', 'PerfPerWattOptimizedOs', 'PerfOptimized', 'Custom'],
                   'nom': 'System Profile', 'groupe': 'SysProfileSettings'},
    'MemTest': {'valeurs': ['Enabled', 'Disabled'], 'nom': 'System Memory Testing', 'groupe': 'MemSettings'},
    'AcPwrRcvry': {'valeurs': ['On', 'Off', 'Last'], 'nom': 'AC Power Recovery', 'groupe': 'SysSecurity'},
    'TpmSecurity': {'valeurs': ['On', 'Off'], 'nom': 'TPM Security', 'groupe': 'SysSecurity'},
    'SystemServiceTag': {'lecture_seule': True, 'nom': 'System Service Tag', 'groupe': 'SysInformation'},
    'SystemBiosVersion': {'lecture_seule': True, 'nom': 'System BIOS Version', 'groupe': 'SysInformation'},
    'SystemModelName': {'lecture_seule': True, 'nom': 'System Model Name', 'groupe': 'SysInformation'},
    'SystemManufacturer': {'lecture_seule': True, 'nom': 'System Manufacturer', 'groupe': 'SysInformation'},
    'SystemCpldVersion': {'lecture_seule': True, 'nom': 'System CPLD Version', 'groupe': 'SysInformation'},
    'SysMemSize': {'lecture_seule': True, 'nom': 'System Memory Size', 'groupe': 'MemSettings'},
}


def bios_informations(sim) -> dict:
    """Attributs BIOS en lecture seule tirés de la définition de la BMC et du matériel de la VM."""
    from ..engine import ErreurBmc
    a = {'SystemServiceTag': sim.cfg.service_tag, 'SystemBiosVersion': sim.cfg.bios_version,
         'SystemModelName': sim.cfg.model, 'SystemManufacturer': 'Dell Inc.', 'SystemCpldVersion': modele(sim)['cpld']}
    try:
        a['SysMemSize'] = f'{round(sim.materiel()["memoire_mo"] / 1024)} GB'
    except (ErreurBmc, KeyError):
        pass
    return a
BIOS_DEFAUT = {'BootSeqRetry': 'Enabled', 'HddFailover': 'Disabled', 'GenericUsbBoot': 'Disabled',
               'SecureBoot': 'Disabled', 'ProcVirtualization': 'Enabled', 'LogicalProc': 'Enabled',
               'SysProfile': 'PerfPerWattOptimizedDapc', 'MemTest': 'Disabled', 'AcPwrRcvry': 'Last',
               'TpmSecurity': 'Off'}

FIRST_BOOT = {'Normal': 'None', 'PXE': 'Pxe', 'HDD': 'Hdd', 'VCD-DVD': 'Cd', 'BIOS': 'BiosSetup',
              'F11': 'BiosSetup', 'vCD-DVD': 'Cd'}


def media_sous_systeme(sim) -> bool:
    """Média virtuel sous Systems (iDRAC 9 firmware ≥ 6.00, iDRAC 10) ou sous Managers (iDRAC 8, iDRAC 9 < 6.00)."""
    v = sim.persona.variante
    if 'media_systeme' in v:
        return v['media_systeme']
    return int(sim.cfg.firmware.split('.')[0]) >= 6


def emplacements_media(sim) -> dict:
    """{'1': chemin Redfish du CD, '2': chemin du disque amovible}."""
    if media_sous_systeme(sim):
        return {'1': f'{SYS}/VirtualMedia/1', '2': f'{SYS}/VirtualMedia/2'}
    return {'1': f'{MGR}/VirtualMedia/CD', '2': f'{MGR}/VirtualMedia/RemovableDisk'}


def modele(sim) -> dict:
    return sim.persona.modeles[sim.cfg.model]


def gen_mgr(sim) -> str:
    return f'{modele(sim)["gen"]}G Monolithic'


def mac_bmc(sim) -> str:
    h = hashlib.sha256(('kbmc-mac:' + sim.id).encode()).digest()
    return 'd0:8e:79:%02x:%02x:%02x' % (h[0], h[1], h[2])


def naa_disque(uuid_vmdk: str) -> str:
    """Identifiant NAA 16 octets dérivé de l'UUID du disque virtuel (forme NAA-6 de VMware : 6000c29…)."""
    u = re.sub(r'[^0-9A-F]', '', uuid_vmdk.upper())
    return ('6000C29' + u)[:32] if u else ''


def dimms(memoire_mo: int) -> list[int]:
    """Découpe la mémoire de la VM en barrettes plausibles (16 Gio, puis le reste) ; total exact."""
    gib, reste = divmod(memoire_mo, 16384)
    out = [16384] * min(gib, 32)
    r = memoire_mo - sum(out)
    if r > 0:
        out.append(r)
    return out


def emplacements_dimm(n: int) -> list[str]:
    noms = []
    for i in range(n):
        cpu = 'A' if i % 2 == 0 else 'B'
        noms.append(f'{cpu}{i // 2 + 1}')
    return noms


# ------------------------------------------------------------------------------------------------ attributs iDRAC
def attributs_bmc(sim) -> dict:
    """Attributs « iDRAC.Embedded.1 » (Redfish Managers/…/Attributes ; racadm « iDRAC.Groupe.Attribut »)."""
    c = sim.cfg
    e = sim.etat['attributs']
    ip, pref = c.network.address.split('/')
    import ipaddress
    masque = str(ipaddress.ip_interface(c.network.address).netmask)
    a = {
        'ServerBoot.1.BootOnce': e.get('ServerBoot.1.BootOnce', 'Disabled'),
        'ServerBoot.1.FirstBootDevice': e.get('ServerBoot.1.FirstBootDevice', 'Normal'),
        'IPv4.1.Address': ip, 'IPv4.1.Netmask': masque, 'IPv4.1.Gateway': c.network.gateway or '0.0.0.0',
        'IPv4.1.DHCPEnable': 'Disabled', 'IPv4.1.Enable': 'Enabled',
        'NIC.1.DNSRacName': c.network.hostname, 'NIC.1.MACAddress': mac_bmc(sim), 'NIC.1.Enable': 'Enabled',
        'NIC.1.Selection': 'Dedicated',
        'IPMILan.1.Enable': 'Enabled' if c.services.ipmi_lan else 'Disabled',
        'IPMILan.1.PrivLimit': 'Administrator', 'IPMILan.1.EncryptionKey': '0' * 40,
        'IPMISOL.1.Enable': 'Enabled', 'IPMISOL.1.BaudRate': '115200',
        'SSH.1.Enable': 'Enabled' if c.services.ssh else 'Disabled', 'SSH.1.Port': str(c.services.ssh_port),
        'WebServer.1.Enable': 'Enabled' if c.services.https else 'Disabled',
        'WebServer.1.HttpsPort': str(c.services.https_port),
        'Redfish.1.Enable': 'Enabled' if c.services.redfish else 'Disabled',
        'VirtualMedia.1.Attached': e.get('VirtualMedia.1.Attached', 'AutoAttach'),
        'VirtualConsole.1.Enable': 'Enabled', 'VirtualConsole.1.PluginType': 'HTML5',
        'VirtualConsole.1.MaxSessions': '6',
        'Info.1.Product': 'Integrated Dell Remote Access Controller', 'Info.1.Version': c.firmware,
        'Info.1.Type': gen_mgr(sim),
        'Time.1.Timezone': e.get('Time.1.Timezone', 'CET'),
        'Info.1.Description': 'This system component provides a complete set of remote management functions '
                              'for PowerEdge servers', 'Info.1.IPMIVersion': '2.0',
        'Info.1.HWModel': f'{sim.persona.variante["titre"]} {gen_mgr(sim)}', 'Info.1.Name': 'iDRAC',
        'Lockdown.1.SystemLockdown': 'Disabled', 'NIC.1.Speed': '1000', 'NIC.1.Duplex': 'Full',
        'NIC.1.DNSDomainName': '', 'NIC.1.SwitchConnection': 'No Link', 'NIC.1.SwitchPortConnection': 'No Link',
        'Network.1.DNSRacName': c.network.hostname, 'IPv6.1.Enable': 'Disabled', 'IPv6.1.Address1': '::',
    }
    for acc in c.accounts:
        n = acc.slot
        a[f'Users.{n}.UserName'] = acc.username
        a[f'Users.{n}.Enable'] = 'Enabled' if acc.enabled else 'Disabled'
        a[f'Users.{n}.Privilege'] = {'Administrator': '0x1ff', 'Operator': '0x1f3', 'ReadOnly': '0x1',
                                     'None': '0x0'}[acc.role]
        a[f'Users.{n}.IpmiLanPrivilege'] = {'Administrator': 'Administrator', 'Operator': 'Operator',
                                            'ReadOnly': 'User', 'None': 'No Access'}[acc.role] \
            if acc.ipmi else 'No Access'
    for k, v in e.items():
        if k.startswith('Notes.'):
            a[k] = v
    for acc in c.accounts:
        a[f'Users.{acc.slot}.SolEnable'] = 'Enabled' if acc.ipmi and acc.role == 'Administrator' else 'Disabled'
    return a


def attributs_systeme(sim) -> dict:
    """Attributs « System.Embedded.1 » (DellAttributes ; racadm « System.Groupe.Attribut »).
    Le nom et la version de l'OS ne sont connus d'un iDRAC qu'avec iSM dans l'OS : vides ici, comme sans iSM."""
    c = sim.cfg
    return {
        'ServerOS.1.HostName': '', 'ServerOS.1.OSName': '', 'ServerOS.1.OSVersion': '',
        'ServerOS.1.ServerPoweredOnTime': '0',
        'ServerInfo.1.ServiceTag': c.service_tag, 'ServerInfo.1.AssetTag': '',
        'ServerPwr.1.PSRedPolicy': 'A/B Grid Redundant', 'ServerPwr.1.PSRapidOn': 'Enabled',
        'ServerTopology.1.DataCenterName': '', 'ServerTopology.1.RackName': '', 'ServerTopology.1.RackSlot': '1',
        'LCD.1.Configuration': 'Service Tag', 'ThermalSettings.1.ThermalProfile': 'Default Thermal Profile Settings',
    }


def attributs_lc(sim) -> dict:
    """Attributs « LifecycleController.Embedded.1 »."""
    return {
        'LCAttributes.1.LifecycleControllerState': 'Enabled', 'LCAttributes.1.CollectSystemInventoryOnRestart':
        'Enabled', 'LCAttributes.1.AutoUpdate': 'Disabled', 'LCAttributes.1.PartConfigurationUpdate':
        'Apply always', 'LCAttributes.1.PartFirmwareUpdate': 'Match firmware of replaced part',
    }


ATTR_ECRITURE = {
    'ServerBoot.1.BootOnce': ('Enabled', 'Disabled'),
    'ServerBoot.1.FirstBootDevice': tuple(FIRST_BOOT),
    'VirtualMedia.1.Attached': ('Detached', 'Attached', 'AutoAttach'),
    'Time.1.Timezone': None,
}


def attribut_ecrire(sim, cle: str, valeur: str, agent: str = ''):
    from ..engine import ErreurBmc
    if cle not in attributs_bmc(sim):
        raise ErreurBmc(f'The property {cle} is not in the list of valid properties for the resource.',
                        'Base.1.12.PropertyUnknown', 400, [cle])
    if cle not in ATTR_ECRITURE:
        raise ErreurBmc(f'The property {cle} is a read only property and cannot be assigned a value.',
                        'Base.1.12.PropertyNotWritable', 400, [cle])
    permis = ATTR_ECRITURE[cle]
    if permis is not None:
        v = next((p for p in permis if p.lower() == str(valeur).lower()), None)
        if v is None:
            raise ErreurBmc(f'The value {valeur} for the property {cle} is not in the list of acceptable values.',
                            'Base.1.12.PropertyValueNotInList', 400, [str(valeur), cle])
        valeur = v
    if cle in ('ServerBoot.1.BootOnce', 'ServerBoot.1.FirstBootDevice'):
        a = attributs_bmc(sim)
        fbd = valeur if cle == 'ServerBoot.1.FirstBootDevice' else a['ServerBoot.1.FirstBootDevice']
        once = valeur if cle == 'ServerBoot.1.BootOnce' else a['ServerBoot.1.BootOnce']
        cible = FIRST_BOOT[fbd]
        sim.regler_demarrage(cible, 'Disabled' if cible == 'None' else ('Once' if once == 'Enabled' else 'Continuous'),
                             agent=agent)
        if cible == 'None':          # BootOnce garde la valeur saisie (FirstBootDevice peut suivre)
            sim.attr_set_interne('ServerBoot.1.BootOnce', once)
            sim.sauver()
        return
    sim.attr_set_interne(cle, valeur)
    sim.sauver()
    sim.lc('RAC1195', f'User changed the attribute {cle} to {valeur}.', categorie='Configuration', agent=agent)


# ------------------------------------------------------------------------------------------------ SCP (XML)
def scp_exporter(sim, cible: str = 'ALL') -> str:
    import xml.sax.saxutils as su
    a = attributs_bmc(sim)
    b = sim.bios()
    lignes = [f'<SystemConfiguration Model="{sim.cfg.model}" ServiceTag="{sim.cfg.service_tag}" '
              f'TimeStamp="{_now()}">']
    if cible in ('ALL', 'IDRAC'):
        lignes.append(' <Component FQDD="iDRAC.Embedded.1">')
        for k, v in a.items():
            if k.startswith('Users.') and 'Password' in k:
                continue
            grp, n, att = k.split('.')
            lignes.append(f'  <Attribute Name="{grp}.{n}#{att}">{su.escape(str(v))}</Attribute>')
        lignes.append(' </Component>')
    if cible in ('ALL', 'BIOS'):
        lignes.append(' <Component FQDD="BIOS.Setup.1-1">')
        for k, v in b.items():
            lignes.append(f'  <Attribute Name="{k}">{su.escape(str(v))}</Attribute>')
        lignes.append(' </Component>')
    lignes.append('</SystemConfiguration>')
    return '\n'.join(lignes) + '\n'


def scp_importer(sim, xml: str, agent: str = '') -> list[str]:
    """Applique un profil SCP (XML ou JSON) : attributs iDRAC écrivables et attributs BIOS. Rend les attributs pris."""
    from ..engine import ErreurBmc
    import json as _j
    import xml.etree.ElementTree as ET
    paires = []
    t = xml.strip()
    if t.startswith('{'):
        try:
            d = _j.loads(t)
        except ValueError:
            raise ErreurBmc('The SCP JSON content is not valid.', 'IDRAC.2.9.SYS041', 400) from None
        for comp in (d.get('SystemConfiguration') or d).get('Components', []):
            for at in comp.get('Attributes', []):
                paires.append((comp.get('FQDD', ''), at.get('Name', ''), str(at.get('Value', ''))))
    else:
        try:
            racine = ET.fromstring(t)
        except ET.ParseError:
            raise ErreurBmc('The SCP XML content is not valid.', 'IDRAC.2.9.SYS041', 400) from None
        for comp in racine.iter('Component'):
            for at in comp.iter('Attribute'):
                paires.append((comp.get('FQDD', ''), at.get('Name', ''), (at.text or '').strip()))
    pris, bios = [], {}
    for fqdd, nom, val in paires:
        if fqdd.startswith('iDRAC'):
            cle = nom.replace('#', '.')
            if cle in ATTR_ECRITURE:
                attribut_ecrire(sim, cle, val, agent)
                pris.append(cle)
        elif fqdd.startswith('BIOS'):
            if nom in BIOS_REGISTRE and not BIOS_REGISTRE[nom].get('lecture_seule'):
                bios[nom] = val
    if bios:
        sim.regler_bios(bios, agent)
        pris += list(bios)
    return pris


def _now() -> str:
    import time
    return time.strftime('%a %b %d %H:%M:%S %Y')
