"""Famille Lenovo : XClarity Controller (ThinkSystem SR630 / SR650 et V2), XClarity Controller 2 (V3), IMM2
(System x M5).

Données fonctionnelles seulement : noms d'attributs UEFI (« Groupe_Réglage ») et de propriétés OEM « Lenovo » tels
que décrits par la documentation publique de l'API Redfish de Lenovo. Les textes des messages sont rédigés pour kbmc.
"""
from __future__ import annotations

import hashlib

SYS = '/redfish/v1/Systems/1'
MGR = '/redfish/v1/Managers/1'
CHS = '/redfish/v1/Chassis/1'
B = 'Base.1.15'

MSG = {
    'deja_on': (f'{B}.OperationNotAllowed', 'The server is already powered on.', 409),
    'deja_off': (f'{B}.OperationNotAllowed', 'The server is already powered off.', 409),
    'eteint': (f'{B}.OperationNotAllowed', 'The server is powered off.', 409),
    'source_absente': (f'{B}.PropertyValueNotInList', 'The boot source {0} is not available on this server.', 400),
    'licence': (f'{B}.LicenseRequired', 'Remote media requires the {p.nom} Advanced or Enterprise feature level.',
                400),
    'licence_console': (f'{B}.LicenseRequired', 'The remote console requires the {p.nom} Advanced or Enterprise '
                        'feature level.', 400),
    'console_eteint': (f'{B}.OperationNotAllowed', 'The remote console is unavailable while the server is powered '
                       'off.', 409),
    'media_connecte': (f'{B}.ResourceInUse', 'A media image is already mounted on this device; unmount it first.',
                       400),
    'media_absent': (f'{B}.OperationNotAllowed', 'No media image is mounted on this device.', 400),
    'media_en_cours': (f'{B}.ResourceInUse', 'The media mount is in progress; retry when it completes.', 409),
    'media_erreur': (f'{B}.GeneralError', 'The media image could not be mounted.', 400),
    'media_format': (f'{B}.PropertyValueFormatError', 'Only .iso and .img images can be mounted.', 400),
    'job_absent': (f'{B}.ResourceMissingAtURI', 'The task {0} does not exist.', 404),
    'certificat': (f'{B}.GeneralError', 'Certificate import failed: {0}', 400),
    'compte_reserve': (f'{B}.ResourceMissingAtURI', 'The account {0} does not exist.', 400),
    'mdp_regle': (f'{B}.PropertyValueFormatError', 'The password does not meet the password requirements (1 to 20 '
                  'printable characters).', 400),
    'non_simule': (f'{B}.ActionNotSupported', 'The operation is not available on this simulated server: {0}', 400),
}

MODE_ATTR = ('BootModes_SystemBootMode', 'UEFIMode', 'LegacyMode')
SECURE_ATTR = ('SecureBootConfiguration_SecureBootStatus', 'Enabled', 'Disabled')

BIOS_REGISTRE = {
    'BootModes_SystemBootMode': {'valeurs': ['UEFIMode', 'LegacyMode'], 'nom': 'System Boot Mode',
                                 'groupe': 'BootModes'},
    'BootModes_InfiniteBootRetry': {'valeurs': ['Enabled', 'Disabled'], 'nom': 'Infinite Boot Retry',
                                    'groupe': 'BootModes'},
    'Processors_IntelVirtualizationTechnology': {'valeurs': ['Enabled', 'Disabled'],
                                                 'nom': 'Intel Virtualization Technology', 'groupe': 'Processors'},
    'Processors_HyperThreading': {'valeurs': ['Enabled', 'Disabled'], 'nom': 'Hyper-Threading',
                                  'groupe': 'Processors'},
    'OperatingModes_ChooseOperatingMode': {'valeurs': ['MaximumEfficiency', 'MaximumPerformance',
                                                       'EfficiencyFavorPerformance', 'EfficiencyFavorPower',
                                                       'Custom'],
                                           'nom': 'Choose Operating Mode', 'groupe': 'OperatingModes'},
    'DevicesandIOPorts_COMPort1': {'valeurs': ['Enabled', 'Disabled'], 'nom': 'COM Port 1',
                                   'groupe': 'DevicesandIOPorts'},
    'DevicesandIOPorts_ConsoleRedirection': {'valeurs': ['Enabled', 'Disabled', 'Auto'],
                                             'nom': 'Console Redirection', 'groupe': 'DevicesandIOPorts'},
    'Power_RestorePolicy': {'valeurs': ['AlwaysOn', 'AlwaysOff', 'Restore'], 'nom': 'Power Restore Policy',
                            'groupe': 'Power'},
    'SecureBootConfiguration_SecureBootStatus': {'lecture_seule': True, 'nom': 'Secure Boot Status',
                                                 'groupe': 'SecureBootConfiguration'},
    'SystemInformation_SerialNumber': {'lecture_seule': True, 'nom': 'Serial Number', 'groupe': 'SystemInformation'},
    'SystemInformation_MachineType': {'lecture_seule': True, 'nom': 'Machine Type/Model',
                                      'groupe': 'SystemInformation'},
    'SystemInformation_UEFIVersion': {'lecture_seule': True, 'nom': 'UEFI Version', 'groupe': 'SystemInformation'},
}
BIOS_DEFAUT = {'BootModes_InfiniteBootRetry': 'Disabled', 'Processors_IntelVirtualizationTechnology': 'Enabled',
               'Processors_HyperThreading': 'Enabled', 'OperatingModes_ChooseOperatingMode': 'EfficiencyFavorPerformance',
               'DevicesandIOPorts_COMPort1': 'Enabled', 'DevicesandIOPorts_ConsoleRedirection': 'Auto',
               'Power_RestorePolicy': 'Restore'}
GROUPES_BIOS = {'BootModes': 'Boot Modes', 'Processors': 'Processors', 'OperatingModes': 'Operating Modes',
                'DevicesandIOPorts': 'Devices and I/O Ports', 'Power': 'Power',
                'SecureBootConfiguration': 'Secure Boot Configuration', 'SystemInformation': 'System Information'}


def modele(sim) -> dict:
    return sim.persona.modeles[sim.cfg.model]


def mtm(sim) -> str:
    """Type-modèle : « 7X06CTO1WW » (XCC) ou « 8871AC1 » (IMM2)."""
    m = modele(sim)['mtm']
    return f'{m}CTO1WW' if sim.persona.id != 'imm2' else f'{m}AC1'


def build(sim, quoi: str = 'build') -> str:
    """Identifiant de build Lenovo (« TGBT62F ») dérivé de la version saisie, stable pour une BMC donnée."""
    v = sim.persona.variante[quoi]
    h = hashlib.sha256(f'{sim.cfg.firmware}{quoi}'.encode()).hexdigest().upper()
    return f'{v}{int(h[:2], 16) % 90 + 10}{chr(65 + int(h[2:4], 16) % 26)}'


def version_bmc(sim) -> str:
    return f'{build(sim)}-{sim.cfg.firmware}'


def version_uefi(sim) -> str:
    return f'{build(sim, "uefi_build")}-{sim.cfg.bios_version}'


def bios_informations(sim) -> dict:
    return {'SystemInformation_SerialNumber': sim.cfg.service_tag, 'SystemInformation_MachineType': mtm(sim),
            'SystemInformation_UEFIVersion': version_uefi(sim)}


def mac_bmc(sim) -> str:
    h = hashlib.sha256(('kbmc-mac:' + sim.id).encode()).digest()
    return '08:94:ef:%02x:%02x:%02x' % (h[0], h[1], h[2])


def attributs_bmc(sim) -> dict:
    c = sim.cfg
    import ipaddress
    return {'hostname': c.network.hostname, 'ip': c.network.address.split('/')[0],
            'mask': str(ipaddress.ip_interface(c.network.address).netmask), 'gateway': c.network.gateway or '0.0.0.0',
            'mac': mac_bmc(sim), 'dhcp': 'disabled', 'ssh': 'enabled' if c.services.ssh else 'disabled',
            'ipmi': 'enabled' if c.services.ipmi_lan else 'disabled', 'licence': sim.persona.licences[c.license]}


def attribut_ecrire(sim, cle: str, valeur: str, agent: str = ''):
    raise sim.erreur('non_simule', f'{cle}={valeur}')
