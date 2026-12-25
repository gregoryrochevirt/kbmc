"""Famille HPE : iLO 5 (ProLiant Gen10 / Gen10 Plus), iLO 6 (Gen11), iLO 7 (Gen12).

Données fonctionnelles seulement : noms d'attributs BIOS (UEFI System Utilities), identifiants de messages de la
forme « iLO.2.x.Nom » et noms de propriétés OEM « Hpe » tels que décrits par la documentation publique de l'API
Redfish d'iLO. Les textes des messages sont rédigés pour kbmc.
"""
from __future__ import annotations

import hashlib

SYS = '/redfish/v1/Systems/1'
MGR = '/redfish/v1/Managers/1'
CHS = '/redfish/v1/Chassis/1'
REG = 'iLO.2.15'

MSG = {
    'deja_on': (f'{REG}.InvalidOperationForSystemState', 'The server is already powered on: the operation is not '
                'possible in the current power state.', 409),
    'deja_off': (f'{REG}.InvalidOperationForSystemState', 'The server is already powered off: the operation is not '
                 'possible in the current power state.', 409),
    'eteint': (f'{REG}.InvalidOperationForSystemState', 'The server is powered off: the operation is not possible '
               'in the current power state.', 409),
    'source_absente': (f'{REG}.UnsupportedOperation', 'The boot source {0} is not available on this server.', 400),
    'licence': (f'{REG}.LicenseKeyRequired', 'Virtual Media requires an iLO Advanced license.', 400),
    'licence_console': (f'{REG}.LicenseKeyRequired', 'The Integrated Remote Console requires an iLO Advanced '
                        'license.', 400),
    'console_eteint': (f'{REG}.InvalidOperationForSystemState', 'The remote console is unavailable while the '
                       'server is powered off.', 409),
    'media_connecte': (f'{REG}.VirtualMediaIsDisabled', 'A virtual media image is already inserted in this drive; '
                       'eject it first.', 400),
    'media_absent': (f'{REG}.UnsupportedOperation', 'No virtual media image is inserted in this drive.', 400),
    'media_en_cours': (f'{REG}.UnsupportedOperation', 'The virtual media connection is in progress; retry when '
                       'it completes.', 409),
    'media_erreur': (f'{REG}.UnsupportedOperation', 'The virtual media image could not be connected.', 400),
    'media_format': (f'{REG}.UnsupportedOperation', 'Only .iso and .img images can be mapped.', 400),
    'job_absent': ('Base.1.4.ResourceMissingAtURI', 'The task {0} does not exist.', 404),
    'certificat': (f'{REG}.UnsupportedOperation', 'Certificate import failed: {0}', 400),
    'compte_reserve': (f'{REG}.UnsupportedOperation', 'The account {0} does not exist on this iLO.', 400),
    'mdp_regle': (f'{REG}.UnsupportedOperation', 'The password does not meet the password requirements (1 to 20 '
                  'printable characters).', 400),
    'non_simule': (f'{REG}.UnsupportedOperation', 'The operation is not available on this simulated server: {0}',
                   400),
}

MODE_ATTR = ('BootMode', 'Uefi', 'LegacyBios')
SECURE_ATTR = ('SecureBootStatus', 'Enabled', 'Disabled')

BIOS_REGISTRE = {
    'BootMode': {'valeurs': ['Uefi', 'LegacyBios'], 'nom': 'Boot Mode', 'groupe': 'BootOptions'},
    'UefiOptimizedBoot': {'valeurs': ['Enabled', 'Disabled'], 'nom': 'UEFI Optimized Boot', 'groupe': 'BootOptions'},
    'BootOrderPolicy': {'valeurs': ['RetryIndefinitely', 'AttemptOnce', 'ResetAfterFailed'],
                        'nom': 'Boot Order Policy', 'groupe': 'BootOptions'},
    'ProcVirtualization': {'valeurs': ['Enabled', 'Disabled'], 'nom': 'Intel(R) Virtualization Technology',
                           'groupe': 'ProcessorOptions'},
    'ProcHyperthreading': {'valeurs': ['Enabled', 'Disabled'], 'nom': 'Intel(R) Hyperthreading',
                           'groupe': 'ProcessorOptions'},
    'IntelProcVtd': {'valeurs': ['Enabled', 'Disabled'], 'nom': 'Intel(R) VT-d', 'groupe': 'ProcessorOptions'},
    'WorkloadProfile': {'valeurs': ['GeneralPowerEfficientCompute', 'GeneralPeakFrequencyCompute',
                                    'GeneralThroughputCompute', 'Virtualization-PowerEfficient',
                                    'Virtualization-MaxPerformance', 'LowLatency', 'Custom'],
                        'nom': 'Workload Profile', 'groupe': 'PowerAndPerformanceOptions'},
    'PowerRegulator': {'valeurs': ['DynamicPowerSavings', 'StaticLowPower', 'StaticHighPerf', 'OsControl'],
                       'nom': 'Power Regulator', 'groupe': 'PowerAndPerformanceOptions'},
    'AutoPowerOn': {'valeurs': ['RestoreLastState', 'AlwaysPowerOn', 'AlwaysPowerOff'],
                    'nom': 'Server Auto Power On', 'groupe': 'ServerAvailability'},
    'VirtualSerialPort': {'valeurs': ['Com1Irq4', 'Com2Irq3', 'Disabled'], 'nom': 'Virtual Serial Port',
                          'groupe': 'SystemOptions'},
    'SecureBootStatus': {'lecture_seule': True, 'nom': 'Secure Boot Status', 'groupe': 'ServerSecurity'},
    'SerialNumber': {'lecture_seule': True, 'nom': 'Serial Number', 'groupe': 'SystemInformation'},
    'ProductId': {'lecture_seule': True, 'nom': 'Product ID', 'groupe': 'SystemInformation'},
    'RomVersion': {'lecture_seule': True, 'nom': 'System ROM', 'groupe': 'SystemInformation'},
}
BIOS_DEFAUT = {'UefiOptimizedBoot': 'Enabled', 'BootOrderPolicy': 'RetryIndefinitely', 'ProcVirtualization': 'Enabled',
               'ProcHyperthreading': 'Enabled', 'IntelProcVtd': 'Enabled',
               'WorkloadProfile': 'GeneralPowerEfficientCompute', 'PowerRegulator': 'DynamicPowerSavings',
               'AutoPowerOn': 'RestoreLastState', 'VirtualSerialPort': 'Com2Irq3'}
GROUPES_BIOS = {'BootOptions': 'Boot Options', 'ProcessorOptions': 'Processor Options',
                'PowerAndPerformanceOptions': 'Power and Performance Options',
                'ServerAvailability': 'Server Availability', 'SystemOptions': 'System Options',
                'ServerSecurity': 'Server Security', 'SystemInformation': 'System Information'}


def modele(sim) -> dict:
    return sim.persona.modeles[sim.cfg.model]


def bios_informations(sim) -> dict:
    return {'SerialNumber': sim.cfg.service_tag, 'ProductId': modele(sim)['produit'], 'RomVersion': rom(sim)}


def rom(sim) -> str:
    """Version de la ROM système : « U30 v2.90 (01/11/2026) » (famille et version saisies dans la BMC)."""
    v = sim.cfg.bios_version
    return v if '(' in v else f'{v} (01/11/2026)'


def mac_bmc(sim) -> str:
    h = hashlib.sha256(('kbmc-mac:' + sim.id).encode()).digest()
    return '94:40:c9:%02x:%02x:%02x' % (h[0], h[1], h[2])


def cle_licence(sim) -> str:
    h = hashlib.sha256(('kbmc-lic:' + sim.id).encode()).hexdigest().upper()
    return '-'.join(['XXXXX'] * 4 + [h[:5]])


def attributs_bmc(sim) -> dict:
    """Réglages d'iLO présentés par la CLI (« show /map1 ») et l'interface : réseau, services, comptes."""
    c = sim.cfg
    ip = c.network.address.split('/')[0]
    import ipaddress
    return {'name': c.network.hostname, 'ip': ip, 'mask': str(ipaddress.ip_interface(c.network.address).netmask),
            'gateway': c.network.gateway or '0.0.0.0', 'mac': mac_bmc(sim), 'dhcp': 'no',
            'ssh': 'yes' if c.services.ssh else 'no', 'ipmi': 'yes' if c.services.ipmi_lan else 'no',
            'https_port': str(c.services.https_port), 'ssh_port': str(c.services.ssh_port),
            'licence': sim.persona.licences[c.license]}


def attribut_ecrire(sim, cle: str, valeur: str, agent: str = ''):
    raise sim.erreur('non_simule', f'{cle}={valeur}')


def privileges(role: str) -> dict:
    tout = role == 'Administrator'
    op = role in ('Administrator', 'Operator')
    return {'LoginPriv': role != 'None', 'RemoteConsolePriv': op, 'VirtualMediaPriv': op,
            'VirtualPowerAndResetPriv': op, 'HostBIOSConfigPriv': tout, 'HostNICConfigPriv': tout,
            'HostStorageConfigPriv': tout, 'SystemRecoveryConfigPriv': tout, 'UserConfigPriv': tout,
            'iLOConfigPriv': tout}


def role_depuis_privileges(p: dict, defaut: str) -> str:
    if not p:
        return defaut
    if p.get('UserConfigPriv') and p.get('iLOConfigPriv'):
        return 'Administrator'
    if p.get('VirtualPowerAndResetPriv') or p.get('RemoteConsolePriv'):
        return 'Operator'
    return 'ReadOnly' if p.get('LoginPriv', True) else 'None'
