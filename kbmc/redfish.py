"""Service Redfish des BMC simulées de la famille Dell (iDRAC 8, 9, 10) ; aides Redfish communes aux familles.

Toutes les ressources sont construites à la demande depuis le modèle du serveur simulé (`engine.ServeurSimule`) :
état réel de la VM, attributs, média virtuel, journaux, tâches. Les chemins et propriétés OEM suivent la
documentation publique Redfish de Dell ; les messages d'erreur suivent le format DMTF (`@Message.ExtendedInfo`).
"""
from __future__ import annotations

import base64
import re
import time
from urllib.parse import quote, unquote

from . import VERSION
from .engine import ErreurBmc, RESET_TYPES, maintenant_iso
from .personas import dell as P
from .personas.dell import CHS, MGR, SYS

RV = '1.17.0'


class NonImplemente(Exception):
    """Ressource ou action absente de la personnalité : journalisée comme requête non implémentée."""


def ref(p: str) -> dict:
    return {'@odata.id': p}


def coll(p: str, typ: str, nom: str, membres: list[str]) -> dict:
    return {'@odata.id': p, '@odata.type': f'#{typ}.{typ}', '@odata.context': f'/redfish/v1/$metadata#{typ}.{typ}',
            'Name': nom, 'Members': [ref(m) for m in membres], 'Members@odata.count': len(membres)}


def res(p: str, typ: str, version: str, **kw) -> dict:
    t = typ.split('.')[-1]
    return {'@odata.id': p, '@odata.type': f'#{typ}.{version}.{t}',
            '@odata.context': f'/redfish/v1/$metadata#{typ}.{t}', **kw}


def ok_status(sante: str = 'OK') -> dict:
    return {'State': 'Enabled', 'Health': sante, 'HealthRollup': sante}


def erreur_json(msgid: str, message: str, args: list | None = None, resolution: str = '') -> dict:
    ext = {'MessageId': msgid, 'Message': message, 'MessageArgs': args or [],
           'MessageArgs@odata.count': len(args or []), 'RelatedProperties': [],
           'RelatedProperties@odata.count': 0, 'Resolution': resolution or 'Correct the request and resubmit.',
           'Severity': 'Warning' if msgid.startswith('Base') else 'Critical'}
    return {'error': {'code': 'Base.1.12.GeneralError',
                      'message': 'A general error has occurred. See ExtendedInfo for more information',
                      '@Message.ExtendedInfo': [ext]}}


# ============================================================================================ lecture (GET)
def lire(sim, p: str) -> dict:
    p = p.rstrip('/') or '/redfish/v1'
    if p == '/redfish':
        return {'v1': '/redfish/v1/'}
    f = ROUTES_GET.get(p)
    if f:
        return f(sim, p)
    for motif, fonc in ROUTES_GET_RE:
        m = motif.fullmatch(p)
        if m:
            return fonc(sim, p, *m.groups())
    raise NonImplemente(p)


def r_racine(sim, p):
    return res('/redfish/v1', 'ServiceRoot', 'v1_15_0', Id='RootService', Name='Root Service', Description='Root Service',
               RedfishVersion=sim.persona.rv, Product='Integrated Dell Remote Access Controller', Vendor='Dell',
               UUID=sim.uuid_service,
               ProtocolFeaturesSupported={'ExpandQuery': {'ExpandAll': True, 'Levels': True, 'Links': True,
                                                          'MaxLevels': 1, 'NoLinks': True},
                                          'FilterQuery': True, 'SelectQuery': True, 'OnlyMemberQuery': True,
                                          'ExcerptQuery': False},
               Systems=ref('/redfish/v1/Systems'), Managers=ref('/redfish/v1/Managers'),
               Chassis=ref('/redfish/v1/Chassis'), SessionService=ref('/redfish/v1/SessionService'),
               AccountService=ref('/redfish/v1/AccountService'), TaskService=ref('/redfish/v1/TaskService'),
               EventService=ref('/redfish/v1/EventService'), UpdateService=ref('/redfish/v1/UpdateService'),
               LicenseService=ref('/redfish/v1/LicenseService'), JsonSchemas=ref('/redfish/v1/JsonSchemas'),
               Registries=ref('/redfish/v1/Registries'), CertificateService=ref('/redfish/v1/CertificateService'),
               Fabrics=ref('/redfish/v1/Fabrics'),
               Links={'Sessions': ref('/redfish/v1/SessionService/Sessions')},
               Oem={'Dell': {'@odata.type': '#DellServiceRoot.v1_0_0.DellServiceRoot', 'IsBranded': 0,
                             'ManagerMACAddress': P.mac_bmc(sim), 'ServiceTag': sim.cfg.service_tag}})


def r_odata(sim, p):
    svc = ['Systems', 'Chassis', 'Managers', 'AccountService', 'SessionService', 'TaskService', 'EventService',
           'UpdateService', 'LicenseService', 'JsonSchemas', 'Registries', 'CertificateService']
    return {'@odata.context': '/redfish/v1/$metadata',
            'value': [{'name': s, 'kind': 'Singleton', 'url': f'/redfish/v1/{s}'} for s in svc]}


# ---------------------------------------------------------------- systèmes
def r_systemes(sim, p):
    return coll(p, 'ComputerSystemCollection', 'Computer System Collection', [SYS])


def r_systeme(sim, p):
    hw = sim.materiel()
    m = P.modele(sim)
    b = sim.etat['boot']
    sockets = max(1, hw['vcpu'] // max(1, hw['coeurs_par_socket']))
    mode = sim.mode_demarrage()
    r = res(SYS, 'ComputerSystem', 'v1_20_0', Id='System.Embedded.1', Name='System', SystemType='Physical',
            HostWatchdogTimer={'FunctionEnabled': False, 'Status': {'State': 'Disabled'}, 'TimeoutAction': 'None'},
            Manufacturer='Dell Inc.', Model=sim.cfg.model, SKU=sim.cfg.service_tag,
            SerialNumber=f'CNIVC00{sim.cfg.service_tag[:5]}', PartNumber='0' + sim.cfg.service_tag[1:6],
            AssetTag='', HostName='', UUID=hw['uuid'], BiosVersion=sim.cfg.bios_version,
            PowerState=sim.alimentation(), IndicatorLED='Lit' if sim.etat.get('identify') else 'Off',
            LocationIndicatorActive=bool(sim.etat.get('identify')),
            Status=ok_status(),
            ProcessorSummary={'Count': sockets, 'CoreCount': hw['vcpu'], 'LogicalProcessorCount': hw['vcpu'],
                              'Model': m['cpu'], 'Status': ok_status()},
            MemorySummary={'TotalSystemMemoryGiB': round(hw['memoire_mo'] / 1024, 2),
                           'MemoryMirroring': 'System', 'Status': ok_status()},
            TrustedModules=[{'InterfaceType': 'TPM2_0', 'Status': {'State': 'Disabled'}}],
            Boot={'BootSourceOverrideEnabled': b['enabled'], 'BootSourceOverrideTarget': b['target'],
                  'BootSourceOverrideTarget@Redfish.AllowableValues': ['None', 'Pxe', 'Floppy', 'Cd', 'Hdd',
                                                                       'BiosSetup', 'Utilities', 'UefiTarget',
                                                                       'SDCard', 'UefiHttp'],
                  'BootSourceOverrideMode': mode, 'UefiTargetBootSourceOverride': b.get('uefi_target'),
                  'BootOptions': ref(f'{SYS}/BootOptions'),
                  'BootOrder': ordre_boot(sim), 'StopBootOnFault': 'Never'},
            Bios=ref(f'{SYS}/Bios'), Processors=ref(f'{SYS}/Processors'), Memory=ref(f'{SYS}/Memory'),
            Storage=ref(f'{SYS}/Storage'), SimpleStorage=ref(f'{SYS}/SimpleStorage'),
            EthernetInterfaces=ref(f'{SYS}/EthernetInterfaces'), NetworkInterfaces=ref(f'{SYS}/NetworkInterfaces'),
            LogServices=ref(f'{SYS}/LogServices'), SecureBoot=ref(f'{SYS}/SecureBoot'),
            PCIeDevices=[], PCIeFunctions=[],
            Links={'Chassis': [ref(CHS)], 'ManagedBy': [ref(MGR)], 'PoweredBy': []},
            Actions={'#ComputerSystem.Reset': {'target': f'{SYS}/Actions/ComputerSystem.Reset',
                                               'ResetType@Redfish.AllowableValues': list(RESET_TYPES)}},
            Oem={'Dell': {'DellSystem': {
                '@odata.id': '/redfish/v1/Dell/Systems/System.Embedded.1/DellSystem',
                '@odata.type': '#DellSystem.v1_4_0.DellSystem', 'BIOSReleaseDate': '03/14/2026',
                'ChassisServiceTag': sim.cfg.service_tag, 'ExpressServiceCode': str(int(sim.cfg.service_tag, 36)),
                'ManagedSystemSize': f'{m["u"]} U', 'NodeID': sim.cfg.service_tag, 'SystemGeneration':
                f'{m["gen"]}G Monolithic', 'SystemID': 2300 + m['gen'], 'LastSystemInventoryTime': maintenant_iso(),
                'CurrentRollupStatus': 'OK', 'CPURollupStatus': 'OK', 'StorageRollupStatus': 'OK',
                'FanRollupStatus': 'OK', 'PSRollupStatus': 'OK', 'TempRollupStatus': 'OK',
                'Name': 'DellSystem', 'Id': 'System.Embedded.1'}}})
    if P.media_sous_systeme(sim):
        r['VirtualMedia'] = ref(f'{SYS}/VirtualMedia')
    return r


def ordre_boot(sim) -> list[str]:
    hw = sim.materiel()
    o = []
    if hw['disques']:
        o.append('Boot0000')
    o.append('Boot0001')
    if hw['cartes']:
        o.append('Boot0002')
    return o


def r_bootoptions(sim, p):
    return coll(p, 'BootOptionCollection', 'Boot Options Collection', [f'{p}/{x}' for x in ordre_boot(sim)])


def r_bootoption(sim, p, n):
    noms = {'Boot0000': ('Disk.Bay.0:' + P.ENCL, 'RAID Controller in Slot Integrated: Disk 0',
                         'HD(1,GPT,00000000-0000-0000-0000-000000000000)'),
            'Boot0001': ('Optical.iDRACVirtual.1-1', 'Virtual Optical Drive', 'PciRoot(0x0)/Pci(0x14,0x0)/USB(0xD,0x0)'),
            'Boot0002': ('NIC.Integrated.1-1-1', 'PXE Device 1: Integrated NIC 1 Port 1 Partition 1',
                         'VenHw(3A191845-5F86-4E78-8FCE-C4CFF59F9DAA)')}
    if n not in ordre_boot(sim):
        raise NonImplemente(p)
    ref_, nom, chemin = noms[n]
    return res(p, 'BootOption', 'v1_0_4', Id=n, Name='Uefi Boot Option', BootOptionReference=n,
               BootOptionEnabled=True, DisplayName=nom, UefiDevicePath=chemin, Description=ref_)


def r_bios(sim, p):
    return res(p, 'Bios', 'v1_2_1', Id='Bios', Name='BIOS Configuration Current Settings',
               AttributeRegistry='BiosAttributeRegistry.v1_0_0', Attributes=dict(
                   sim.bios(), **P.bios_informations(sim)),
               Actions={'#Bios.ResetBios': {'target': f'{SYS}/Bios/Actions/Bios.ResetBios'},
                        '#Bios.ChangePassword': {'target': f'{SYS}/Bios/Actions/Bios.ChangePassword'}},
               **{'@Redfish.Settings': {'@odata.type': '#Settings.v1_3_5.Settings',
                                        'SettingsObject': ref(f'{SYS}/Bios/Settings'),
                                        'SupportedApplyTimes': ['OnReset', 'AtMaintenanceWindowStart',
                                                                'InMaintenanceWindowOnReset']}})


def r_bios_settings(sim, p):
    return res(p, 'Bios', 'v1_2_1', Id='Settings', Name='BIOS Configuration Pending Settings',
               Attributes=dict(sim.etat['bios_pending']),
               **{'@Redfish.SettingsApplyTime': {'@odata.type': '#Settings.v1_3_5.PreferredApplyTime',
                                                 'ApplyTime': 'OnReset'}})


def r_bios_registre(sim, p):
    ent = []
    for k, r in P.BIOS_REGISTRE.items():
        e = {'AttributeName': k, 'DisplayName': r['nom'], 'ReadOnly': bool(r.get('lecture_seule')),
             'Type': 'Enumeration' if 'valeurs' in r else 'String', 'MenuPath': './' + r['groupe']}
        if 'valeurs' in r:
            e['Value'] = [{'ValueName': v, 'ValueDisplayName': v} for v in r['valeurs']]
        ent.append(e)
    return res(p, 'AttributeRegistry', 'v1_3_6', Id='BiosAttributeRegistry.v1_0_0', Name='BIOS Attribute Registry',
               Language='en', OwningEntity='kbmc', RegistryVersion='1.0.0', RegistryEntries={'Attributes': ent})


def r_processeurs(sim, p):
    hw = sim.materiel()
    n = max(1, hw['vcpu'] // max(1, hw['coeurs_par_socket']))
    return coll(p, 'ProcessorCollection', 'Processors Collection', [f'{p}/CPU.Socket.{i + 1}' for i in range(n)])


def r_processeur(sim, p, i):
    hw = sim.materiel()
    m = P.modele(sim)
    n = max(1, hw['vcpu'] // max(1, hw['coeurs_par_socket']))
    if not 1 <= int(i) <= n:
        raise NonImplemente(p)
    c = hw['coeurs_par_socket']
    return res(p, 'Processor', 'v1_18_0', Id=f'CPU.Socket.{i}', Name='CPU', Socket=f'CPU.Socket.{i}',
               Manufacturer='Intel', Model=m['cpu'], ProcessorType='CPU', ProcessorArchitecture='x86',
               InstructionSet='x86-64', TotalCores=c, TotalEnabledCores=c, TotalThreads=c,
               MaxSpeedMHz=m['cpu_vitesse'] + 1400, OperatingSpeedMHz=m['cpu_vitesse'], Status=ok_status())


def r_memoires(sim, p):
    hw = sim.materiel()
    n = len(P.dimms(hw['memoire_mo']))
    return coll(p, 'MemoryCollection', 'Memory Devices Collection',
                [f'{p}/DIMM.Socket.{s}' for s in P.emplacements_dimm(n)])


def r_memoire(sim, p, s):
    hw = sim.materiel()
    d = P.dimms(hw['memoire_mo'])
    noms = P.emplacements_dimm(len(d))
    if s not in noms:
        raise NonImplemente(p)
    mo = d[noms.index(s)]
    m = P.modele(sim)
    serie = hashlib_hex(sim.id + s)[:8].upper()
    return res(p, 'Memory', 'v1_17_0', Id=f'DIMM.Socket.{s}', Name='DIMM ' + s, DeviceLocator='DIMM.Socket.' + s,
               CapacityMiB=mo, MemoryDeviceType='DDR5' if m['gen'] == 16 else 'DDR4', MemoryType='DRAM',
               OperatingSpeedMhz=m['dimm_vitesse'], Manufacturer='Hynix Semiconductor', PartNumber='HMA82GR7DJR8N-XN',
               SerialNumber=serie, RankCount=2, BaseModuleType='RDIMM', ErrorCorrection='MultiBitECC',
               Status=ok_status())


def hashlib_hex(s: str) -> str:
    import hashlib
    return hashlib.sha256(s.encode()).hexdigest()


def r_stockages(sim, p):
    return coll(p, 'StorageCollection', 'Storage Collection', [f'{p}/{P.CTRL}'])


def disques_rf(sim) -> list[dict]:
    hw = sim.materiel()
    out = []
    for i, d in enumerate(hw['disques']):
        out.append({'id': f'Disk.Bay.{i}:{P.ENCL}', 'octets': d['octets'], 'naa': P.naa_disque(d['uuid']),
                    'serie': 'S' + hashlib_hex(d['uuid'] or str(i))[:13].upper(), 'n': i, 'nom': d['nom']})
    return out


def r_stockage(sim, p):
    m = P.modele(sim)
    ds = disques_rf(sim)
    return res(p, 'Storage', 'v1_15_0', Id=P.CTRL, Name=m['perc'], Description='RAID Controller',
               Drives=[ref(f'{p}/Drives/{d["id"]}') for d in ds], **{'Drives@odata.count': len(ds)},
               Volumes=ref(f'{p}/Volumes'), Status=ok_status(),
               StorageControllers=[{'@odata.id': f'{p}#/StorageControllers/0', 'MemberId': P.CTRL,
                                    'Name': m['perc'], 'Manufacturer': 'DELL', 'Model': m['perc'],
                                    'FirmwareVersion': '52.26.0-5179', 'SpeedGbps': 12,
                                    'SupportedControllerProtocols': ['PCIe'],
                                    'SupportedDeviceProtocols': ['SAS', 'SATA', 'NVMe'],
                                    'SupportedRAIDTypes': ['RAID0', 'RAID1', 'RAID5', 'RAID6', 'RAID10', 'RAID50',
                                                           'RAID60'],
                                    'CacheSummary': {'TotalCacheSizeMiB': 8192}, 'Status': ok_status()}],
               Links={'Enclosures': [ref(CHS)]},
               Oem={'Dell': {'DellController': {'ControllerMode': 'RAID', 'PersonalityMode': 'RAID-Mode',
                                                'CurrentControllerMode': 'Supported', 'RealtimeCapability': 'Capable',
                                                'SecurityStatus': 'EncryptionCapable'}}})


def r_volumes(sim, p):
    return coll(p, 'VolumeCollection', 'Storage Volume Collection', [])


def r_disque(sim, p, did):
    d = next((x for x in disques_rf(sim) if x['id'] == did), None)
    if d is None:
        raise NonImplemente(p)
    return res(p, 'Drive', 'v1_17_0', Id=d['id'], Name=f'Solid State Disk 0:1:{d["n"]}',
               CapacityBytes=d['octets'], MediaType='SSD', Protocol='SAS', Manufacturer='TOSHIBA',
               Model='KPM6XRUG960G', Revision='B028', SerialNumber=d['serie'], BlockSizeBytes=512,
               CapableSpeedGbs=24, NegotiatedSpeedGbs=24, RotationSpeedRPM=0, PredictedMediaLifeLeftPercent=100,
               PhysicalLocation={'PartLocation': {'LocationOrdinalValue': d['n'], 'LocationType': 'Slot'}},
               Identifiers=[{'DurableNameFormat': 'NAA', 'DurableName': d['naa']}] if d['naa'] else [],
               HotspareType='None', EncryptionAbility='None', EncryptionStatus='Unencrypted',
               Status=ok_status(), Links={'Volumes': [], 'Chassis': ref(CHS)},
               Oem={'Dell': {'DellPhysicalDisk': {'RaidStatus': 'NonRAID', 'Slot': d['n'],
                                                  'Connector': 0, 'DriveFormFactor': 'Drive2_5'}}})


def cartes_rf(sim) -> list[dict]:
    hw = sim.materiel()
    return [{'id': f'NIC.Integrated.1-{i + 1}-1', **c} for i, c in enumerate(hw['cartes'])]


def r_cartes(sim, p):
    return coll(p, 'EthernetInterfaceCollection', 'System Ethernet Interface Collection',
                [f'{p}/{c["id"]}' for c in cartes_rf(sim)])


def r_carte(sim, p, cid):
    c = next((x for x in cartes_rf(sim) if x['id'] == cid), None)
    if c is None:
        raise NonImplemente(p)
    mac = c['mac'].upper()
    return res(p, 'EthernetInterface', 'v1_9_0', Id=cid, Name='System Ethernet Interface',
               Description=f'Integrated NIC 1 Port {cid.split("-")[1]} Partition 1', MACAddress=mac,
               PermanentMACAddress=mac, LinkStatus='LinkUp' if c['connecte'] else 'LinkDown', SpeedMbps=10000,
               FullDuplex=True, AutoNeg=True, InterfaceEnabled=True, MTUSize=1500,
               Status=ok_status() if c['connecte'] else {'State': 'Enabled', 'Health': 'OK'},
               IPv4Addresses=[], IPv6Addresses=[])


def r_journaux_sys(sim, p):
    return coll(p, 'LogServiceCollection', 'Log Service Collection', [f'{p}/Sel'])


def r_journaux_mgr(sim, p):
    return coll(p, 'LogServiceCollection', 'Log Service Collection', [f'{p}/Lclog', f'{p}/Sel', f'{p}/FaultList'])


def r_journal(sim, p, base, nom):
    if nom not in ('Sel', 'Lclog', 'FaultList'):
        raise NonImplemente(p)
    a = {'#LogService.ClearLog': {'target': f'{p}/Actions/LogService.ClearLog'}} if nom == 'Sel' else {}
    return res(p, 'LogService', 'v1_5_0', Id=nom, Name={'Sel': 'Log Entry Collection', 'Lclog': 'Log Entry '
                                                        'Collection', 'FaultList': 'FaultList Entries'}[nom],
               LogEntryType='SEL' if nom == 'Sel' else 'Oem', OverWritePolicy='WrapsWhenFull',
               MaxNumberOfRecords=1024 if nom == 'Sel' else 50000, ServiceEnabled=True, DateTime=maintenant_iso(),
               Entries=ref(f'{p}/Entries'), Actions=a, Status=ok_status())


def entree_rf(p: str, e: dict, sel: bool) -> dict:
    return res(f'{p}/{e["id"]}', 'LogEntry', 'v1_15_0', Id=str(e['id']), Name='Log Entry', Created=maintenant_iso(e['ts']),
               EntryType='SEL' if sel else 'Oem', OemRecordFormat='Dell' if not sel else None,
               MessageId=e['msgid'] if sel else f'IDRAC.2.9.{e["msgid"]}', Message=e['message'],
               Severity={'Informational': 'OK', 'Warning': 'Warning', 'Critical': 'Critical'}.get(e['severite'], 'OK'),
               SensorType='SEL' if sel else None, EntryCode='Assert' if sel else None,
               Oem={'Dell': {'Category': e['categorie'], 'Agent': e['agent'] or 'iDRAC'}} if not sel else {})


def r_entrees(sim, p, base, nom):
    if nom not in ('Sel', 'Lclog', 'FaultList'):
        raise NonImplemente(p)
    if nom == 'FaultList':
        return coll(p, 'LogEntryCollection', 'Log Entry Collection', []) | {'Members': []}
    t = 'sel' if nom == 'Sel' else 'lc'
    ent = sim.entrees(t, 200)
    r = coll(p, 'LogEntryCollection', 'Log Entry Collection', [])
    r['Members'] = [entree_rf(p, e, t == 'sel') for e in ent]
    r['Members@odata.count'] = len(ent)
    return r


def r_entree(sim, p, base, nom, eid):
    t = 'sel' if nom == 'Sel' else 'lc'
    for e in sim.entrees(t, 5000):
        if str(e['id']) == eid:
            return entree_rf(p.rsplit('/', 1)[0], e, t == 'sel')
    raise NonImplemente(p)


def r_secureboot(sim, p):
    try:
        on = sim.materiel()['secure_boot']
    except ErreurBmc:
        on = False
    return res(p, 'SecureBoot', 'v1_1_0', Id='SecureBoot', Name='UEFI Secure Boot', SecureBootEnable=on,
               SecureBootCurrentBoot='Enabled' if on else 'Disabled', SecureBootMode='DeployedMode',
               Actions={'#SecureBoot.ResetKeys': {'target': f'{p}/Actions/SecureBoot.ResetKeys'}})


# ---------------------------------------------------------------- média virtuel
def media_rf(sim, p: str, emp: str) -> dict:
    m = sim.media(emp)
    cd = emp == '1'
    nom_id = p.rsplit('/', 1)[-1]
    inserted = bool(m['inserted']) and m['etat'] in ('connecte', 'telechargement', 'depot', 'montage')
    return res(p, 'VirtualMedia', 'v1_6_0', Id=nom_id, Name='Virtual CD' if cd else 'Virtual Removable Disk',
               Description='iDRAC Virtual Media Services Settings',
               MediaTypes=['CD', 'DVD'] if cd else ['USBStick'], Image=m['image'] if inserted else None,
               ImageName=(m['image'] or '').replace('\\', '/').rsplit('/', 1)[-1] if inserted else None,
               Inserted=inserted, WriteProtected=True, ConnectedVia=m['connected_via'] if inserted else 'NotConnected',
               TransferProtocolType=m['protocole'] if inserted and m['protocole'] in ('HTTP', 'HTTPS', 'NFS', 'CIFS')
               else None, TransferMethod='Stream', UserName=m['user'] if inserted else None,
               Password=None, Status={'State': 'Enabled', 'Health': 'OK'} if not m['erreur'] else
               {'State': 'Enabled', 'Health': 'Warning'},
               Actions={'#VirtualMedia.EjectMedia': {'target': f'{p}/Actions/VirtualMedia.EjectMedia'},
                        '#VirtualMedia.InsertMedia': {
                            'target': f'{p}/Actions/VirtualMedia.InsertMedia',
                            'TransferMethod@Redfish.AllowableValues': ['Stream'],
                            'TransferProtocolType@Redfish.AllowableValues': ['CIFS', 'HTTP', 'HTTPS', 'NFS']}})


def r_medias_sys(sim, p):
    if not P.media_sous_systeme(sim):
        raise NonImplemente(p)
    return coll(p, 'VirtualMediaCollection', 'Virtual Media Services', list(P.emplacements_media(sim).values()))


def r_medias_mgr(sim, p):
    m = [] if P.media_sous_systeme(sim) else list(P.emplacements_media(sim).values())
    return coll(p, 'VirtualMediaCollection', 'Virtual Media Services', m)


def r_media(sim, p, *_):
    for emp, chemin in P.emplacements_media(sim).items():
        if chemin == p:
            return media_rf(sim, p, emp)
    raise NonImplemente(p)


# ---------------------------------------------------------------- managers
def r_managers(sim, p):
    return coll(p, 'ManagerCollection', 'Manager Collection', [MGR])


def r_manager(sim, p):
    r = res(MGR, 'Manager', 'v1_17_0', Id='iDRAC.Embedded.1', Name='Manager', ManagerType='BMC',
            Description='BMC', Model=P.gen_mgr(sim), FirmwareVersion=sim.cfg.firmware, UUID=sim.uuid_service,
            ServiceIdentification=sim.cfg.service_tag, DateTime=maintenant_iso(), DateTimeLocalOffset='+01:00',
            PowerState='On', Status=ok_status(),
            EthernetInterfaces=ref(f'{MGR}/EthernetInterfaces'), NetworkProtocol=ref(f'{MGR}/NetworkProtocol'),
            LogServices=ref(f'{MGR}/LogServices'), VirtualMedia=ref(f'{MGR}/VirtualMedia'),
            SerialInterfaces=ref(f'{MGR}/SerialInterfaces'), Certificates=ref(f'{MGR}/Certificates'),
            GraphicalConsole={'ConnectTypesSupported': ['KVMIP'], 'MaxConcurrentSessions': 6,
                              'ServiceEnabled': True},
            SerialConsole={'ConnectTypesSupported': ['SSH', 'IPMI'], 'MaxConcurrentSessions': 0,
                           'ServiceEnabled': True},
            CommandShell={'ConnectTypesSupported': ['SSH', 'IPMI'], 'MaxConcurrentSessions': 5,
                          'ServiceEnabled': sim.cfg.services.ssh},
            Links={'ManagerForServers': [ref(SYS)], 'ManagerForChassis': [ref(CHS)], 'ManagerInChassis': ref(CHS),
                   'Oem': {'Dell': {'DellJobService': ref('/redfish/v1/Dell/Managers/iDRAC.Embedded.1/DellJobService'),
                                    'DellLCService': ref('/redfish/v1/Dell/Managers/iDRAC.Embedded.1/DellLCService'),
                                    'Jobs': ref(f'{MGR}/Jobs')}}},
            Actions={'#Manager.Reset': {'target': f'{MGR}/Actions/Manager.Reset',
                                        'ResetType@Redfish.AllowableValues': ['GracefulRestart']},
                     'Oem': {'#OemManager.ExportSystemConfiguration': {
                         'target': f'{MGR}/Actions/Oem/EID_674_Manager.ExportSystemConfiguration'},
                         '#OemManager.ImportSystemConfiguration': {
                             'target': f'{MGR}/Actions/Oem/EID_674_Manager.ImportSystemConfiguration'},
                         '#OemManager.ImportSystemConfigurationPreview': {
                             'target': f'{MGR}/Actions/Oem/EID_674_Manager.ImportSystemConfigurationPreview'}}},
            Oem={'Dell': {'DelliDRACCard': {'@odata.id': '/redfish/v1/Dell/Managers/iDRAC.Embedded.1/DelliDRACCard',
                                            'IPMIVersion': '2.0', 'URLString': f'https://{sim.ip}:443',
                                            'LastSystemInventoryTime': maintenant_iso(),
                                            'LastUpdateTime': maintenant_iso()}}})
    return r


def r_attributs(sim, p):
    return res(p, 'DellAttributes', 'v1_0_0', Id='iDRAC.Embedded.1', Name='OEMAttributeRegistry',
               Description='This schema provides the oem attributes', AttributeRegistry='ManagerAttributeRegistry.v1_0_0',
               Attributes=sim.attributs())


def r_mgr_nics(sim, p):
    return coll(p, 'EthernetInterfaceCollection', 'Ethernet Network Interface Collection', [f'{p}/NIC.1'])


def r_mgr_nic(sim, p):
    import ipaddress
    c = sim.cfg.network
    i = ipaddress.ip_interface(c.address)
    return res(p, 'EthernetInterface', 'v1_9_0', Id='NIC.1', Name='Manager Ethernet Interface',
               Description='Management Network Interface', HostName=c.hostname, FQDN=c.hostname,
               MACAddress=P.mac_bmc(sim).upper(), PermanentMACAddress=P.mac_bmc(sim).upper(), SpeedMbps=1000,
               AutoNeg=True, FullDuplex=True, InterfaceEnabled=True, LinkStatus='LinkUp', MTUSize=1500,
               IPv4Addresses=[{'Address': str(i.ip), 'SubnetMask': str(i.netmask), 'AddressOrigin': 'Static',
                               'Gateway': c.gateway or '0.0.0.0'}],
               IPv4StaticAddresses=[{'Address': str(i.ip), 'SubnetMask': str(i.netmask),
                                     'Gateway': c.gateway or '0.0.0.0'}],
               DHCPv4={'DHCPEnabled': False}, NameServers=[], StaticNameServers=[], Status=ok_status())


def r_protocoles(sim, p):
    s = sim.cfg.services
    return res(p, 'ManagerNetworkProtocol', 'v1_9_0', Id='NetworkProtocol', Name='Manager Network Protocol',
               HostName=sim.cfg.network.hostname, FQDN=sim.cfg.network.hostname,
               HTTP={'Port': 80, 'ProtocolEnabled': True}, HTTPS={'Port': s.https_port, 'ProtocolEnabled': s.https,
                                                                   'Certificates': ref(f'{p}/HTTPS/Certificates')},
               SSH={'Port': s.ssh_port, 'ProtocolEnabled': s.ssh}, IPMI={'Port': s.ipmi_port,
                                                                          'ProtocolEnabled': s.ipmi_lan},
               KVMIP={'Port': 5900, 'ProtocolEnabled': True}, VirtualMedia={'Port': 443, 'ProtocolEnabled': True},
               SNMP={'Port': 161, 'ProtocolEnabled': False}, NTP={'ProtocolEnabled': False, 'NTPServers': []},
               SSDP={'ProtocolEnabled': False, 'Port': 1900}, Telnet={'Port': 23, 'ProtocolEnabled': False},
               Status=ok_status())


def r_certs_https(sim, p):
    return coll(p, 'CertificateCollection', 'Certificate Collection', [f'{p}/SecurityCertificate.1'])


def r_cert_https(sim, p):
    from . import crypto
    pem, _ = sim.app.certificat(sim.id)
    i = crypto.infos_certificat(pem)
    return res(p, 'Certificate', 'v1_7_0', Id='SecurityCertificate.1', Name='HTTPS Certificate',
               CertificateString=pem, CertificateType='PEM', ValidNotBefore=i['debut'], ValidNotAfter=i['fin'],
               Subject={'CommonName': sim.cfg.network.hostname}, Issuer={'CommonName': sim.cfg.network.hostname},
               SerialNumber=i['serie'], Fingerprint=i['empreinte_sha256'], FingerprintHashAlgorithm='TPM_ALG_SHA256',
               KeyUsage=['KeyEncipherment', 'ServerAuthentication'])


def r_jobs(sim, p):
    return coll(p, 'DellJobCollection', 'JobQueue', [f'{p}/{j["Id"]}' for j in sim.jobs()])


def job_rf(sim, j: dict, p: str) -> dict:
    d = {k: v for k, v in j.items() if k not in ('cree', 'scp_contenu', 'scp_cible')}
    return {'@odata.id': p, '@odata.type': '#DellJob.v1_5_0.DellJob',
            '@odata.context': '/redfish/v1/$metadata#DellJob.DellJob', 'Description': 'Job Instance',
            'ActualRunningStartTime': None, 'ActualRunningStopTime': None, **d}


def r_job(sim, p, jid):
    return job_rf(sim, sim.job(jid), p)


def r_taches(sim, p):
    return coll(p, 'TaskCollection', 'Task Collection', [f'{p}/{j["Id"]}' for j in sim.jobs()])


def r_tache(sim, p, jid):
    j = sim.job(jid)
    etat = {'Scheduled': 'Pending', 'New': 'New', 'Running': 'Running', 'Completed': 'Completed',
            'Failed': 'Exception', 'CompletedWithErrors': 'Completed', 'Downloaded': 'Pending'}.get(j['JobState'],
                                                                                                    'Running')
    r = res(p, 'Task', 'v1_6_0', Id=jid, Name=j['Name'], TaskState=etat,
            TaskStatus='OK' if j['JobState'] != 'Failed' else 'Critical', PercentComplete=j['PercentComplete'],
            StartTime=maintenant_iso(j['cree']), EndTime=j.get('CompletionTime'),
            Messages=[{'MessageId': f'IDRAC.2.9.{j.get("MessageId") or "SYS053"}', 'Message': j['Message']}],
            Oem={'Dell': job_rf(sim, j, f'{MGR}/Jobs/{jid}')})
    if j.get('scp_contenu') and j['JobState'] == 'Completed':
        return {'__brut__': j['scp_contenu']}
    return r


def r_jobservice(sim, p):
    return res(p, 'DellJobService', 'v1_5_0', Id='DellJobService', Name='DellJobService',
               Actions={'#DellJobService.DeleteJobQueue': {
                   'target': f'{p}/Actions/DellJobService.DeleteJobQueue'},
                   '#DellJobService.SetupJobQueue': {'target': f'{p}/Actions/DellJobService.SetupJobQueue'}})


def r_lcservice(sim, p):
    return res(p, 'DellLCService', 'v1_7_0', Id='DellLCService', Name='DellLCService',
               Actions={f'#DellLCService.{a}': {'target': f'{p}/Actions/DellLCService.{a}'}
                        for a in ('GetRemoteServicesAPIStatus', 'GetRSStatus', 'ExportServerScreenShot')})


def r_licences_dell(sim, p):
    lic = P.licences(sim)[sim.cfg.license]
    return coll(p, 'DellLicenseCollection', 'DellLicenseCollection',
                [f'{p}/{sim.cfg.service_tag}{lic[1]}' for _ in [0] if lic])


# ---------------------------------------------------------------- licences (DMTF)
def id_licence(sim) -> str | None:
    lic = P.licences(sim)[sim.cfg.license]
    return f'{sim.cfg.service_tag}_{lic[1]}' if lic else None


def r_licservice(sim, p):
    return res(p, 'LicenseService', 'v1_1_0', Id='LicenseService', Name='License Service', ServiceEnabled=True,
               Licenses=ref(f'{p}/Licenses'),
               Actions={'#LicenseService.Install': {'target': f'{p}/Actions/LicenseService.Install',
                                                    'TransferProtocol@Redfish.AllowableValues': ['HTTP', 'HTTPS',
                                                                                                 'CIFS', 'NFS']}})


def r_licences(sim, p):
    i = id_licence(sim)
    return coll(p, 'LicenseCollection', 'License Collection', [f'{p}/{i}'] if i else [])


def r_licence(sim, p, lid):
    i = id_licence(sim)
    if lid != i:
        raise NonImplemente(p)
    nom = P.licences(sim)[sim.cfg.license][0]
    return res(p, 'License', 'v1_1_0', Id=i, Name=nom, Description=nom, EntitlementId=i,
               LicenseType='Production', LicenseOrigin='Installed', Removable=True, AuthorizationScope='Device',
               InstallDate=maintenant_iso(time.time() - 86400 * 30), Status=ok_status(),
               Links={'AuthorizedDevices': [ref(MGR)]})


# ---------------------------------------------------------------- châssis
def r_chassis_coll(sim, p):
    return coll(p, 'ChassisCollection', 'Chassis Collection', [CHS])


def r_chassis(sim, p):
    m = P.modele(sim)
    return res(CHS, 'Chassis', 'v1_23_0', Id='System.Embedded.1', Name='Computer System Chassis',
               ChassisType='RackMount', Manufacturer='Dell Inc.', Model=sim.cfg.model, SKU=sim.cfg.service_tag,
               AssetTag='',
               SerialNumber=f'CNIVC00{sim.cfg.service_tag[:5]}', PartNumber='0' + sim.cfg.service_tag[1:6],
               PowerState=sim.alimentation(), IndicatorLED='Lit' if sim.etat.get('identify') else 'Off',
               LocationIndicatorActive=bool(sim.etat.get('identify')), Status=ok_status(),
               PhysicalSecurity={'IntrusionSensor': 'Normal', 'IntrusionSensorNumber': 115,
                                 'IntrusionSensorReArm': 'Manual'},
               PowerSubsystem=ref(f'{CHS}/PowerSubsystem'), ThermalSubsystem=ref(f'{CHS}/ThermalSubsystem'),
               Location={'Placement': {'Rack': '', 'Row': '', 'RackOffset': 1, 'RackOffsetUnits': 'EIA_310'}},
               Thermal=ref(f'{CHS}/Thermal'), Power=ref(f'{CHS}/Power'), Sensors=ref(f'{CHS}/Sensors'),
               NetworkAdapters=ref(f'{CHS}/NetworkAdapters'), PCIeDevices=ref(f'{CHS}/PCIeDevices'),
               Links={'ComputerSystems': [ref(SYS)], 'ManagedBy': [ref(MGR)], 'ManagersInChassis': [ref(MGR)],
                      'Drives': [], 'Storage': [ref(f'{SYS}/Storage/{P.CTRL}')]},
               Actions={'#Chassis.Reset': {'target': f'{CHS}/Actions/Chassis.Reset',
                                           'ResetType@Redfish.AllowableValues': ['On', 'ForceOff']}},
               Oem={'Dell': {'DellChassis': {'CanBeFRUed': True, 'SystemGeneration': f'{m["gen"]}G Monolithic'}}})


CAPTEURS_TEMP = [('System Board Inlet Temp', 22, 3, 42, 47), ('System Board Exhaust Temp', 34, 8, 70, 75),
                 ('CPU1 Temp', 46, 3, 95, 100), ('CPU2 Temp', 44, 3, 95, 100)]
VENTILOS = [f'System Board Fan{i}{x}' for i in range(1, 5) for x in 'AB']


def _on(sim) -> bool:
    try:
        return sim.alimentation() == 'On'
    except ErreurBmc:
        return False


def r_thermal(sim, p):
    on = _on(sim)
    t = []
    for i, (n, v, lnc, uc, unr) in enumerate(CAPTEURS_TEMP):
        val = v if on else 18 + i
        t.append({'@odata.id': f'{p}#/Temperatures/{i}', 'MemberId': f'iDRAC.Embedded.1#{n.replace(" ", "")}',
                  'Name': n, 'ReadingCelsius': val, 'LowerThresholdCritical': lnc, 'UpperThresholdCritical': uc,
                  'UpperThresholdFatal': unr, 'Status': ok_status(), 'PhysicalContext': 'SystemBoard'})
    f = [{'@odata.id': f'{p}#/Fans/{i}', 'MemberId': f'0x17||Fan.Embedded.{n[-2:]}', 'Name': n,
          'FanName': n, 'Reading': (6840 + 120 * (i % 3)) if on else 0, 'ReadingUnits': 'RPM',
          'LowerThresholdCritical': 480, 'Status': ok_status()} for i, n in enumerate(VENTILOS)]
    return res(p, 'Thermal', 'v1_7_1', Id='Thermal', Name='Thermal', Temperatures=t, Fans=f,
               **{'Temperatures@odata.count': len(t), 'Fans@odata.count': len(f)})


def r_power(sim, p):
    on = _on(sim)
    conso = conso_watts(sim)
    return res(p, 'Power', 'v1_7_1', Id='Power', Name='Power',
               PowerControl=[{'@odata.id': f'{p}#/PowerControl/0', 'MemberId': 'PowerControl', 'Name': 'System Power Control',
                              'PowerConsumedWatts': conso, 'PowerCapacityWatts': 1400,
                              'PowerMetrics': {'AverageConsumedWatts': conso, 'MaxConsumedWatts': conso + 60,
                                               'MinConsumedWatts': 9, 'IntervalInMin': 60}}],
               PowerSupplies=[{'@odata.id': f'{p}#/PowerSupplies/{i}', 'MemberId': f'PSU.Slot.{i + 1}',
                               'Name': f'PS{i + 1} Status', 'PowerCapacityWatts': 1400, 'LineInputVoltage': 230,
                               'PowerSupplyType': 'AC', 'Model': 'PWR SPLY,1400W,RDNT,LTON',
                               'FirmwareVersion': '00.1B.53', 'Status': ok_status()} for i in range(2)],
               Voltages=[{'@odata.id': f'{p}#/Voltages/{i}', 'MemberId': f'PS{i + 1}Voltage', 'Name': f'PS{i + 1} Voltage 1',
                          'ReadingVolts': 230 if on else 230, 'Status': ok_status()} for i in range(2)],
               Redundancy=[{'@odata.id': f'{p}#/Redundancy/0', 'MemberId': 'PSRedundancy', 'Name': 'PS Redundancy',
                            'Mode': 'N+m', 'MinNumNeeded': 1, 'MaxNumSupported': 2, 'Status': ok_status()}])


def conso_watts(sim) -> int:
    return 212 if _on(sim) else 9


def r_capteurs(sim, p):
    ids = [n.replace(' ', '') for n, *_ in CAPTEURS_TEMP] + ['SystemBoardPwrConsumption'] + \
        [quote(n) for n in VENTILOS]
    return coll(p, 'SensorCollection', 'Sensors', [f'{p}/{i}' for i in ids])


def r_capteur(sim, p, sid):
    sid = unquote(sid)
    for i, (n, v, lnc, uc, unr) in enumerate(CAPTEURS_TEMP):
        if n.replace(' ', '') == sid:
            return res(p, 'Sensor', 'v1_7_0', Id=sid, Name=n, ReadingType='Temperature', ReadingUnits='Cel',
                       Reading=v if _on(sim) else 18 + i, Status=ok_status(),
                       Thresholds={'UpperCritical': {'Reading': uc}, 'LowerCritical': {'Reading': lnc}})
    if sid == 'SystemBoardPwrConsumption':
        return res(p, 'Sensor', 'v1_7_0', Id=sid, Name='System Board Pwr Consumption', ReadingType='Power',
                   ReadingUnits='W', Reading=conso_watts(sim), Status=ok_status(), PhysicalContext='SystemBoard',
                   Thresholds={'UpperCritical': {'Reading': 1736}, 'UpperCaution': {'Reading': 1582}})
    for i, n in enumerate(VENTILOS):
        if n == sid:
            return res(p, 'Sensor', 'v1_7_0', Id=sid, Name=n, FanName=n, ReadingType='Rotational',
                       ReadingUnits='RPM', Reading=(6840 + 120 * (i % 3)) if _on(sim) else 0, Status=ok_status(),
                       FQDD=f'Fan.Embedded.{n[-2:]}', Thresholds={'LowerCritical': {'Reading': 480}},
                       Oem={'Dell': {'CurrentState': 'Normal', 'DeviceID': f'iDRAC.Embedded.1#{n.replace(" ", "")}'}})
    raise NonImplemente(p)


def r_ventilos(sim, p):
    """ThermalSubsystem/Fans (Redfish 2020.4 et suivants ; membres développés pour « $expand »)."""
    on = _on(sim)
    base = p.split('?')[0]
    m = [{'@odata.id': f'{base}/Fan.Embedded.{n[-2:]}', '@odata.type': '#Fan.v1_5_0.Fan', 'Id': f'Fan.Embedded.{n[-2:]}',
          'Name': n, 'HotPluggable': True, 'Location': {'PartLocation': {'ServiceLabel': n, 'LocationType': 'Slot'}},
          'SpeedPercent': {'SpeedRPM': (6840 + 120 * (i % 3)) if on else 0, 'DataSourceUri':
                           f'{CHS}/Sensors/{quote(n)}'}, 'Status': ok_status(),
          'Oem': {'Dell': {'FanPWM': 31 if on else 0}}} for i, n in enumerate(VENTILOS)]
    return {'@odata.id': base, '@odata.type': '#FanCollection.FanCollection', 'Name': 'Fan Collection',
            'Members': m, 'Members@odata.count': len(m)}


def r_ventilo(sim, p, fid):
    for m in r_ventilos(sim, f'{CHS}/ThermalSubsystem/Fans')['Members']:
        if m['Id'] == f'Fan.Embedded.{fid}':
            return m
    raise NonImplemente(p)


def _bloc_alim(sim, i: int) -> dict:
    p = f'{CHS}/PowerSubsystem/PowerSupplies/PSU.Slot.{i}'
    return res(p, 'PowerSupply', 'v1_5_0', Id=f'PSU.Slot.{i}', Name=f'PS{i} Status', Manufacturer='DELL',
               Model='PWR SPLY,1400W,RDNT,LTON', PartNumber='0CMPGM', SerialNumber=f'PH16{sim.cfg.service_tag}{i}',
               FirmwareVersion='00.1B.53', PowerCapacityWatts=1400, PowerSupplyType='AC', HotPluggable=True,
               LineInputVoltage=230, Status=ok_status(),
               Location={'PartLocation': {'ServiceLabel': f'PSU {i}', 'LocationType': 'Bay', 'LocationOrdinalValue': i}},
               Oem={'Dell': {'DellPowerSupplyView': {
                   'DetailedState': 'Presence Detected', 'DeviceDescription': f'Power Supply {i}',
                   'RedTypeOfSet': ['N+1', 'NotRedundant'], 'Range1MaxInputPowerWatts': 1568,
                   'RedMinNumberNeeded': 1, 'RedundancyStatus': 'Full', 'powerSupplyStateCapabilitiesUnique': 0}}})


def r_alims(sim, p):
    return coll(p, 'PowerSupplyCollection', 'Power Supply Collection',
                [f'{p}/PSU.Slot.{i}' for i in (1, 2)])


def r_alim(sim, p, i):
    return _bloc_alim(sim, int(i))


def r_dell_attributs(sim, p, fqdd):
    a = {'iDRAC.Embedded.1': P.attributs_bmc, 'System.Embedded.1': P.attributs_systeme,
         'LifecycleController.Embedded.1': P.attributs_lc}[fqdd](sim)
    a = {k: v for k, v in a.items() if not (k.startswith('Users.') and 'Password' in k)}
    return {'@odata.id': p, '@odata.type': '#DellAttributes.v1_0_0.DellAttributes', 'Id': fqdd,
            'Name': {'iDRAC.Embedded.1': 'iDRAC Attributes', 'System.Embedded.1': 'System Attributes',
                     'LifecycleController.Embedded.1': 'Lifecycle Controller Attributes'}[fqdd],
            'Description': 'This schema provides the oem attributes', 'AttributeRegistry': 'ManagerAttributeRegistry.v1_0_0',
            'Attributes': a}


def r_dell_attributs_coll(sim, p):
    return coll(p, 'DellAttributesCollection', 'DellAttributes Collection',
                [f'{p}/{f}' for f in ('iDRAC.Embedded.1', 'System.Embedded.1', 'LifecycleController.Embedded.1')])


def _coll_dell(p: str, typ: str, nom: str, membres: list[dict]) -> dict:
    """Collection OEM Dell : comme sur iDRAC 9, les membres sont rendus développés."""
    return {'@odata.id': p, '@odata.type': f'#{typ}Collection.{typ}Collection', 'Name': nom,
            'Description': f'Collection of {typ}', 'Members': membres, 'Members@odata.count': len(membres)}


def r_dell_video(sim, p):
    return _coll_dell(p, 'DellVideo', 'DellVideoCollection', [{
        '@odata.id': f'{p}/Video.Embedded.1-1', '@odata.type': '#DellVideo.v1_0_0.DellVideo',
        'Id': 'Video.Embedded.1-1', 'Name': 'DellVideo', 'Description': 'Embedded Video Controller 1',
        'DeviceDescription': 'Embedded Video Controller 1', 'FQDD': 'Video.Embedded.1-1', 'Key': 'Video.Embedded.1-1',
        'Manufacturer': 'Matrox Electronics Systems Ltd.', 'BusNumber': 3, 'DeviceNumber': 0, 'FunctionNumber': 0}])


def r_dell_controleurs(sim, p):
    m = P.modele(sim)
    return _coll_dell(p, 'DellController', 'DellControllerCollection', [{
        '@odata.id': f'{p}/{P.CTRL}', '@odata.type': '#DellController.v1_5_0.DellController', 'Id': P.CTRL,
        'Name': 'DellController', 'CacheSizeInMB': 8192, 'CachecadeCapability': 'NotSupported',
        'ControllerFirmwareVersion': '52.26.0-5179', 'DeviceCardDataBusWidth': '8x or x8',
        'DeviceCardManufacturer': 'DELL', 'DeviceCardSlotLength': 'Other', 'DeviceCardSlotType': 'Other',
        'DriverVersion': 'Not Applicable', 'EncryptionCapability': 'LocalKeyManagementCapable',
        'EncryptionMode': 'None', 'MaxAvailablePCILinkSpeed': 'Generation 4', 'MaxPossiblePCILinkSpeed':
        'Generation 4', 'PCISlot': None, 'PatrolReadState': 'Stopped', 'RollupStatus': 'Ok', 'SASAddress':
        '5F4EE0802E7C9F00', 'SecurityStatus': 'EncryptionCapable', 'SlicedVDCapability': 'Supported',
        'SupportControllerBootMode': 'Supported', 'SupportEnhancedAutoForeignImport': 'Supported',
        'SupportRAID10UnevenSpans': 'Supported', 'T10PICapability': 'NotSupported', 'ProductName': m['perc']}])


def r_dell_logiciels(sim, p):
    return _coll_dell(p, 'DellSoftwareInventory', 'DellSoftwareInventoryCollection', [
        {'@odata.id': f'{p}/{fid}', '@odata.type': '#DellSoftwareInventory.v1_2_0.DellSoftwareInventory',
         'Id': fid, 'Name': nom, 'ElementName': nom, 'VersionString': v, 'Status': 'Installed',
         'IsEntity': True, 'ComponentType': 'FRMW', 'InstallationDate': maintenant_iso(time.time() - 86400 * 30)}
        for fid, nom, v in composants_firmware(sim)])


def r_dell_vide(typ: str):
    return lambda sim, p: _coll_dell(p, typ, f'{typ}Collection', [])


def r_dell_capteurs(sim, p):
    on = _on(sim)
    m = []

    def ajout(nom, type_, lecture, etat='Normal'):
        i = f'iDRAC.Embedded.1_0x23_{nom.replace(" ", "")}'
        m.append({'@odata.id': f'{p}/{i}', '@odata.type': '#DellSensor.v1_1_0.DellSensor', 'Id': i,
                  'ElementName': nom, 'SensorType': type_, 'CurrentReading': lecture, 'HealthState': 'OK',
                  'EnabledState': 'Enabled', 'CurrentState': etat})
    for i, (n, v, *_r) in enumerate(CAPTEURS_TEMP):
        ajout(n, 'Temperature', v if on else 18 + i)
    ajout('System Board CMOS Battery', 'Other', 0, 'Good')
    ajout('System Board Intrusion', 'Other', 0, 'Normal')
    for i in (1, 2):
        ajout(f'PS{i} Voltage 1', 'Voltage', 230)
    ajout('System Board Pwr Consumption', 'Current', conso_watts(sim))
    return _coll_dell(p, 'DellSensor', 'DellSensorCollection', m)


def r_sous_systeme_alim(sim, p):
    return res(p, 'PowerSubsystem', 'v1_1_0', Id='PowerSubsystem', Name='Power Subsystem',
               CapacityWatts=1400, Status=ok_status(), PowerSupplies=ref(f'{p}/PowerSupplies'),
               PowerSupplyRedundancy=[{'RedundancyType': 'Failover', 'MaxSupportedInGroup': 2, 'MinNeededInGroup': 1,
                                       'Status': ok_status(), 'RedundancyGroup': [
                                           ref(f'{p}/PowerSupplies/PSU.Slot.{i}') for i in (1, 2)]}])


def r_sous_systeme_thermique(sim, p):
    return res(p, 'ThermalSubsystem', 'v1_0_0', Id='ThermalSubsystem', Name='Thermal Subsystem',
               Status=ok_status(), Fans=ref(f'{p}/Fans'))


# ---------------------------------------------------------------- services
def r_sessionservice(sim, p):
    return res(p, 'SessionService', 'v1_1_8', Id='SessionService', Name='Session Service', ServiceEnabled=True,
               SessionTimeout=1800, Sessions=ref(f'{p}/Sessions'), Status=ok_status())


def r_sessions(sim, p):
    sim.fermer_sessions_expirees()
    return coll(p, 'SessionCollection', 'Session Collection', [f'{p}/{s["id"]}' for s in sim.sessions.values()])


def r_session(sim, p, sid):
    s = next((x for x in sim.sessions.values() if x['id'] == sid), None)
    if s is None:
        raise NonImplemente(p)
    return res(p, 'Session', 'v1_6_0', Id=sid, Name='User Session', UserName=s['user'], SessionType='Redfish',
               ClientOriginIPAddress=s['origine'], CreatedTime=maintenant_iso(s['cree']))


def r_accountservice(sim, p):
    return res(p, 'AccountService', 'v1_12_0', Id='AccountService', Name='Account Service', ServiceEnabled=True,
               AuthFailureLoggingThreshold=2, MinPasswordLength=0, MaxPasswordLength=20,
               AccountLockoutThreshold=0, AccountLockoutDuration=0, AccountLockoutCounterResetAfter=0,
               LocalAccountAuth='Enabled', Accounts=ref(f'{p}/Accounts'), Roles=ref(f'{p}/Roles'),
               Status=ok_status())


def r_comptes(sim, p):
    return coll(p, 'ManagerAccountCollection', 'Accounts Collection', [f'{p}/{i}' for i in range(1, 17)])


def r_compte(sim, p, n):
    n = int(n)
    if not 1 <= n <= 16:
        raise NonImplemente(p)
    a = next((x for x in sim.cfg.accounts if x.slot == n), None)
    return res(p, 'ManagerAccount', 'v1_10_0', Id=str(n), Name='User Account', Description='User Account',
               UserName=a.username if a else '', RoleId=a.role if a else 'None', Enabled=bool(a and a.enabled),
               Locked=False, Password=None, AccountTypes=['Redfish', 'SNMP', 'OEM', 'HostConsole', 'ManagerConsole',
                                                          'IPMI', 'KVMIP', 'VirtualMedia', 'WebUI'],
               Links={'Role': ref(f'/redfish/v1/AccountService/Roles/{a.role if a else "None"}')})


def r_roles(sim, p):
    return coll(p, 'RoleCollection', 'Roles', [f'{p}/{r}' for r in ('Administrator', 'Operator', 'ReadOnly', 'None')])


def r_role(sim, p, r):
    priv = {'Administrator': ['Login', 'ConfigureManager', 'ConfigureUsers', 'ConfigureComponents',
                              'ConfigureSelf'],
            'Operator': ['Login', 'ConfigureComponents', 'ConfigureSelf'], 'ReadOnly': ['Login', 'ConfigureSelf'],
            'None': []}
    if r not in priv:
        raise NonImplemente(p)
    return res(p, 'Role', 'v1_3_1', Id=r, Name=r, RoleId=r, IsPredefined=True, AssignedPrivileges=priv[r])


def r_taskservice(sim, p):
    return res(p, 'TaskService', 'v1_2_0', Id='TaskService', Name='Task Service', ServiceEnabled=True,
               CompletedTaskOverWritePolicy='Oldest', LifeCycleEventOnTaskStateChange=True, DateTime=maintenant_iso(),
               Tasks=ref(f'{p}/Tasks'), Status=ok_status())


def r_eventservice(sim, p):
    return res(p, 'EventService', 'v1_7_2', Id='EventService', Name='Event Service', ServiceEnabled=False,
               DeliveryRetryAttempts=3, DeliveryRetryIntervalSeconds=5,
               EventFormatTypes=['Event', 'MetricReport'], RegistryPrefixes=['Base', 'IDRAC'],
               Subscriptions=ref(f'{p}/Subscriptions'), Status={'State': 'Disabled', 'Health': 'OK'})


def r_abonnements(sim, p):
    return coll(p, 'EventDestinationCollection', 'Event Subscriptions Collection', [])


def r_updateservice(sim, p):
    return res(p, 'UpdateService', 'v1_11_0', Id='UpdateService', Name='Update Service', ServiceEnabled=True,
               FirmwareInventory=ref(f'{p}/FirmwareInventory'), HttpPushUri=f'{p}/FirmwareInventory',
               Status=ok_status(), Actions={'#UpdateService.SimpleUpdate': {
                   'target': f'{p}/Actions/UpdateService.SimpleUpdate',
                   'TransferProtocol@Redfish.AllowableValues': ['HTTP', 'HTTPS', 'NFS', 'CIFS']}})


def composants_firmware(sim) -> list[tuple[str, str, str]]:
    m = P.modele(sim)
    return [(f'Installed-25227-{sim.cfg.firmware}', 'Integrated Dell Remote Access Controller', sim.cfg.firmware),
            (f'Installed-159-{sim.cfg.bios_version}', 'BIOS', sim.cfg.bios_version),
            (f'Installed-27763-{m["cpld"]}', 'System CPLD', m['cpld']),
            ('Installed-109229-52.26.0-5179', m['perc'], '52.26.0-5179')]


def r_firmwares(sim, p):
    return coll(p, 'SoftwareInventoryCollection', 'Firmware Inventory Collection',
                [f'{p}/{i}' for i, *_ in composants_firmware(sim)])


def r_firmware(sim, p, fid):
    for i, nom, v in composants_firmware(sim):
        if i == fid:
            return res(p, 'SoftwareInventory', 'v1_9_0', Id=i, Name=nom, Version=v, Updateable=True,
                       Status=ok_status(), SoftwareId=i.split('-')[1])
    raise NonImplemente(p)


def r_registres(sim, p):
    return coll(p, 'MessageRegistryFileCollection', 'Registry File Collection', [f'{p}/Messages', f'{p}/BaseMessages'])


def r_registre(sim, p, nom):
    if nom not in ('Messages', 'BaseMessages'):
        raise NonImplemente(p)
    reg = {'Messages': 'IDRAC.2.9', 'BaseMessages': 'Base.1.12.0'}[nom]
    return res(p, 'MessageRegistryFile', 'v1_1_3', Id=nom, Name=f'{nom} Registry File', Registry=reg,
               Languages=['en'], Location=[{'Language': 'en', 'Uri': f'/redfish/v1/Registries/{nom}/{reg}'}])


def r_dell_carte(sim, p):
    m = r_manager(sim, MGR)['Oem']['Dell']['DelliDRACCard']
    return {'@odata.id': p, '@odata.type': '#DelliDRACCard.v1_1_0.DelliDRACCard', 'Id': 'iDRAC.Embedded.1-1_0x23_IDRACinfo',
            'Name': 'DelliDRACCard', 'Description': 'An instance of DelliDRACCard will have data specific to the '
            'Integrated Dell Remote Access Controller (iDRAC) in the managed system.', **m}


def r_dell_systeme(sim, p):
    sy = r_systeme(sim, SYS)
    d = dict(sy['Oem']['Dell']['DellSystem'])
    d.setdefault('smbiosGUID', str(sy.get('UUID', '')).lower())
    if p != d.get('@odata.id'):
        d['@odata.id'] = p
    d.setdefault('MaxCPUSockets', 2)
    d.setdefault('MaxDIMMSlots', 32)
    d.setdefault('MaxPCIeSlots', 3)
    d.setdefault('ChassisSystemHeightUnit', P.modele(sim)['u'])
    d.setdefault('ChassisModel', '')
    d.setdefault('RACType', 'Monolithic')
    return d


def r_schemas(sim, p):
    return coll(p, 'JsonSchemaFileCollection', 'JsonSchemaFile Collection', [])


def r_certservice(sim, p):
    return res(p, 'CertificateService', 'v1_0_4', Id='CertificateService', Name='Certificate Service',
               CertificateLocations=ref('/redfish/v1/CertificateService/CertificateLocations'),
               Actions={'#CertificateService.GenerateCSR': {
                   'target': '/redfish/v1/CertificateService/Actions/CertificateService.GenerateCSR'},
                   '#CertificateService.ReplaceCertificate': {
                       'target': '/redfish/v1/CertificateService/Actions/CertificateService.ReplaceCertificate'}})


def r_certlocs(sim, p):
    return res(p, 'CertificateLocations', 'v1_0_2', Id='CertificateLocations', Name='Certificate Locations',
               Links={'Certificates': [ref(f'{MGR}/NetworkProtocol/HTTPS/Certificates/SecurityCertificate.1')]})


def r_vide(nom, typ):
    return lambda sim, p: coll(p, typ, nom, [])


ROUTES_GET = {
    '/redfish/v1': r_racine, '/redfish/v1/odata': r_odata,
    '/redfish/v1/Systems': r_systemes, SYS: r_systeme, f'{SYS}/Bios': r_bios, f'{SYS}/Bios/Settings': r_bios_settings,
    '/redfish/v1/Registries/BiosAttributeRegistry': r_bios_registre,
    f'{SYS}/BootOptions': r_bootoptions, f'{SYS}/Processors': r_processeurs, f'{SYS}/Memory': r_memoires,
    f'{SYS}/Storage': r_stockages, f'{SYS}/Storage/{P.CTRL}': r_stockage,
    f'{SYS}/Storage/{P.CTRL}/Volumes': r_volumes, f'{SYS}/EthernetInterfaces': r_cartes,
    f'{SYS}/NetworkInterfaces': r_vide('Network Interface Collection', 'NetworkInterfaceCollection'),
    f'{SYS}/SimpleStorage': r_vide('Simple Storage Collection', 'SimpleStorageCollection'),
    f'{SYS}/LogServices': r_journaux_sys, f'{SYS}/SecureBoot': r_secureboot, f'{SYS}/VirtualMedia': r_medias_sys,
    '/redfish/v1/Managers': r_managers, MGR: r_manager, f'{MGR}/Attributes': r_attributs,
    '/redfish/v1/Managers/System.Embedded.1/Attributes': lambda sim, p: r_dell_attributs(sim, p, 'System.Embedded.1'),
    '/redfish/v1/Managers/LifecycleController.Embedded.1/Attributes':
        lambda sim, p: r_dell_attributs(sim, p, 'LifecycleController.Embedded.1'),
    f'{MGR}/EthernetInterfaces': r_mgr_nics, f'{MGR}/EthernetInterfaces/NIC.1': r_mgr_nic,
    f'{MGR}/NetworkProtocol': r_protocoles, f'{MGR}/NetworkProtocol/HTTPS/Certificates': r_certs_https,
    f'{MGR}/NetworkProtocol/HTTPS/Certificates/SecurityCertificate.1': r_cert_https,
    f'{MGR}/LogServices': r_journaux_mgr, f'{MGR}/VirtualMedia': r_medias_mgr, f'{MGR}/Jobs': r_jobs,
    f'{MGR}/SerialInterfaces': r_vide('Serial Interface Collection', 'SerialInterfaceCollection'),
    f'{MGR}/Certificates': r_vide('Certificate Collection', 'CertificateCollection'),
    f'{MGR}/Oem/Dell/DellLicenses': r_licences_dell,
    '/redfish/v1/Dell/Managers/iDRAC.Embedded.1/DellJobService': r_jobservice,
    '/redfish/v1/Dell/Managers/iDRAC.Embedded.1/DellLCService': r_lcservice,
    '/redfish/v1/Dell/Managers/iDRAC.Embedded.1/DelliDRACCard': r_dell_carte,
    '/redfish/v1/Dell/Systems/System.Embedded.1/DellSystem': r_dell_systeme,
    f'{SYS}/Oem/Dell/DellSystem/System.Embedded.1': r_dell_systeme,
    f'{SYS}/Oem/Dell/DellVideo': r_dell_video, f'{SYS}/Oem/Dell/DellControllers': r_dell_controleurs,
    f'{SYS}/Oem/Dell/DellSensors': r_dell_capteurs,
    f'{MGR}/Oem/Dell/DellAttributes': r_dell_attributs_coll,
    '/redfish/v1/UpdateService/Oem/Dell/DellSoftwareInventory': r_dell_logiciels,
    f'{CHS}/Oem/Dell/DellNIC': r_dell_vide('DellNIC'), f'{CHS}/Oem/Dell/DellFC': r_dell_vide('DellFC'),
    f'{CHS}/Oem/Dell/DellEnclosureFanSensors': r_dell_vide('DellEnclosureFanSensor'),
    f'{CHS}/Oem/Dell/DellEnclosureTemperatureSensors': r_dell_vide('DellEnclosureTemperatureSensor'),
    f'{CHS}/PowerSubsystem/Oem/Dell/DellControllerBattery': r_dell_vide('DellControllerBattery'),
    f'{CHS}/ThermalSubsystem/Fans': r_ventilos, f'{CHS}/ThermalSubsystem': r_sous_systeme_thermique,
    f'{CHS}/PowerSubsystem': r_sous_systeme_alim,
    f'{CHS}/PowerSubsystem/PowerSupplies': r_alims,
    '/redfish/v1/Chassis': r_chassis_coll, CHS: r_chassis, f'{CHS}/Thermal': r_thermal, f'{CHS}/Power': r_power,
    f'{CHS}/Sensors': r_capteurs,
    f'{CHS}/NetworkAdapters': r_vide('Network Adapter Collection', 'NetworkAdapterCollection'),
    f'{CHS}/PCIeDevices': r_vide('PCIe Device Collection', 'PCIeDeviceCollection'),
    '/redfish/v1/SessionService': r_sessionservice, '/redfish/v1/SessionService/Sessions': r_sessions,
    '/redfish/v1/AccountService': r_accountservice, '/redfish/v1/AccountService/Accounts': r_comptes,
    '/redfish/v1/AccountService/Roles': r_roles, '/redfish/v1/TaskService': r_taskservice,
    '/redfish/v1/TaskService/Tasks': r_taches, '/redfish/v1/EventService': r_eventservice,
    '/redfish/v1/EventService/Subscriptions': r_abonnements, '/redfish/v1/UpdateService': r_updateservice,
    '/redfish/v1/UpdateService/FirmwareInventory': r_firmwares, '/redfish/v1/LicenseService': r_licservice,
    '/redfish/v1/LicenseService/Licenses': r_licences, '/redfish/v1/Registries': r_registres,
    '/redfish/v1/JsonSchemas': r_schemas, '/redfish/v1/CertificateService': r_certservice,
    '/redfish/v1/CertificateService/CertificateLocations': r_certlocs,
    '/redfish/v1/Fabrics': r_vide('Fabric Collection', 'FabricCollection'),
}
_e = re.escape
ROUTES_GET_RE = [
    (re.compile(_e(SYS) + r'/BootOptions/(Boot\d{4})'), r_bootoption),
    (re.compile(_e(SYS) + r'/Processors/CPU\.Socket\.(\d+)'), r_processeur),
    (re.compile(_e(SYS) + r'/Memory/DIMM\.Socket\.([AB]\d+)'), r_memoire),
    (re.compile(_e(SYS) + r'/Storage/' + _e(P.CTRL) + r'/Drives/(Disk\.Bay\.\d+:' + _e(P.ENCL) + ')'), r_disque),
    (re.compile(_e(SYS) + r'/EthernetInterfaces/(NIC\.Integrated\.1-\d+-1)'), r_carte),
    (re.compile(r'(' + _e(SYS) + '|' + _e(MGR) + r')/LogServices/(\w+)'), r_journal),
    (re.compile(r'(' + _e(SYS) + '|' + _e(MGR) + r')/LogServices/(\w+)/Entries'), r_entrees),
    (re.compile(r'(' + _e(SYS) + '|' + _e(MGR) + r')/LogServices/(\w+)/Entries/(\d+)'), r_entree),
    (re.compile(r'(' + _e(SYS) + r'/VirtualMedia/[12]|' + _e(MGR) + r'/VirtualMedia/(?:CD|RemovableDisk))'), r_media),
    (re.compile(_e(MGR) + r'/Jobs/(JID_\d+)'), r_job),
    (re.compile(r'/redfish/v1/TaskService/Tasks/(JID_\d+)'), r_tache),
    (re.compile(r'/redfish/v1/SessionService/Sessions/(\d+)'), r_session),
    (re.compile(r'/redfish/v1/AccountService/Accounts/(\d+)'), r_compte),
    (re.compile(r'/redfish/v1/AccountService/Roles/(\w+)'), r_role),
    (re.compile(r'/redfish/v1/LicenseService/Licenses/([0-9A-Z_]+)'), r_licence),
    (re.compile(_e(CHS) + r'/Sensors/([\w%. -]+)'), r_capteur),
    (re.compile(_e(CHS) + r'/PowerSubsystem/PowerSupplies/PSU\.Slot\.([12])'), r_alim),
    (re.compile(_e(CHS) + r'/ThermalSubsystem/Fans/Fan\.Embedded\.([1-4][AB])'), r_ventilo),
    (re.compile(_e(MGR) + r'/Oem/Dell/DellAttributes/(iDRAC\.Embedded\.1|System\.Embedded\.1|'
                r'LifecycleController\.Embedded\.1)'), r_dell_attributs),
    (re.compile(r'/redfish/v1/Registries/(\w+)'), r_registre),
    (re.compile(r'/redfish/v1/UpdateService/FirmwareInventory/(Installed-[\w.-]+)'), r_firmware),
]


# ============================================================================================ écritures
def _tache_reponse(sim, j) -> tuple[int, dict | None, dict]:
    return 202, None, {'Location': f'{MGR}/Jobs/{j["Id"]}'}


def poster(sim, p: str, corps: dict, agent: str) -> tuple[int, dict | None, dict]:
    """Actions Redfish. Rend (statut, corps, en-têtes)."""
    p = p.rstrip('/')
    if p == f'{SYS}/Actions/ComputerSystem.Reset':
        t = corps.get('ResetType')
        if not t:
            raise ErreurBmc('The action ComputerSystem.Reset requires the parameter ResetType to be present in the '
                            'request body.', 'Base.1.12.ActionParameterMissing', 400, ['ComputerSystem.Reset',
                                                                                         'ResetType'])
        sim.reset(t, agent)
        return 204, None, {}
    if p == f'{CHS}/Actions/Chassis.Reset':
        sim.reset({'On': 'On', 'ForceOff': 'ForceOff'}.get(corps.get('ResetType'), corps.get('ResetType') or ''), agent)
        return 204, None, {}
    for emp, chemin in P.emplacements_media(sim).items():
        if p == f'{chemin}/Actions/VirtualMedia.InsertMedia':
            img = corps.get('Image')
            if not img:
                raise ErreurBmc('The action InsertMedia requires the parameter Image to be present in the request '
                                'body.', 'Base.1.12.ActionParameterMissing', 400, ['InsertMedia', 'Image'])
            proto = corps.get('TransferProtocolType')
            if proto and proto not in ('CIFS', 'HTTP', 'HTTPS', 'NFS'):
                raise ErreurBmc(f'The value {proto} for the parameter TransferProtocolType is not supported.',
                                'Base.1.12.ActionParameterValueNotInList', 400, [proto, 'TransferProtocolType'])
            if corps.get('Inserted') is False:
                raise ErreurBmc('The value false for the parameter Inserted is not supported.',
                                'Base.1.12.ActionParameterValueNotInList', 400, ['false', 'Inserted'])
            sim.inserer(emp, img, corps.get('UserName') or '', corps.get('Password') or '', '', agent)
            return 204, None, {}
        if p == f'{chemin}/Actions/VirtualMedia.EjectMedia':
            sim.ejecter(emp, agent)
            return 204, None, {}
    if p == f'{MGR}/Jobs' or p == '/redfish/v1/Managers/iDRAC.Embedded.1/Jobs':
        cible = corps.get('TargetSettingsURI')
        if cible != f'{SYS}/Bios/Settings':
            raise ErreurBmc(f'The value {cible} for the property TargetSettingsURI is not supported.',
                            'Base.1.12.PropertyValueNotInList', 400, [str(cible), 'TargetSettingsURI'])
        if not sim.etat['bios_pending']:
            raise ErreurBmc('No pending data present to create a Configuration job.', 'IDRAC.2.9.SUP0130', 400)
        j = sim.creer_job('ConfigBIOS:BIOS.Setup.1-1', 'BIOSConfiguration', cible=cible)
        return 200, None, {'Location': f'{MGR}/Jobs/{j["Id"]}'}
    if p == '/redfish/v1/Dell/Managers/iDRAC.Embedded.1/DellJobService/Actions/DellJobService.DeleteJobQueue':
        sim.supprimer_job(corps.get('JobID') or 'JID_CLEARALL', agent)
        return 200, {'@Message.ExtendedInfo': [{'MessageId': 'IDRAC.2.9.SUP020',
                                                'Message': 'Successfully deleted the job(s).'}]}, {}
    if p.startswith('/redfish/v1/Dell/Managers/iDRAC.Embedded.1/DellLCService/Actions/DellLCService.'):
        a = p.rsplit('.', 1)[1]
        if a in ('GetRemoteServicesAPIStatus', 'GetRSStatus'):
            return 200, {'LCStatus': 'Ready', 'RTStatus': 'Ready', 'ServerStatus': 'OutOfPOST' if
                         _on(sim) else 'PoweredOff', 'Status': 'Ready', 'TelemetryStatus': 'Ready',
                         '@Message.ExtendedInfo': [{'MessageId': 'IDRAC.2.9.LC061',
                                                    'Message': 'Lifecycle Controller Remote Services is ready.'}]}, {}
        if a == 'ExportServerScreenShot':
            png = sim.hyp.capture_ecran(sim.vm)
            return 200, {'ServerScreenShotFile': base64.b64encode(png).decode()}, {}
    if p == f'{MGR}/Actions/Oem/EID_674_Manager.ImportSystemConfiguration' or \
            p == f'{MGR}/Actions/Oem/EID_674_Manager.ImportSystemConfigurationPreview':
        contenu = corps.get('ImportBuffer')
        if not contenu:
            raise ErreurBmc('Import from a network share is not available; use ImportBuffer.',
                            'IDRAC.2.9.SYS045', 400)
        apercu = p.endswith('Preview')
        j = sim.creer_job('Preview configuration' if apercu else 'Import Configuration', 'SystemConfigurationProfile'
                          if not apercu else 'ImportConfigurationPreview', etat='Running',
                          message='Importing Server Configuration Profile.')
        try:
            if apercu:
                import xml.etree.ElementTree as ET
                if not contenu.strip().startswith('{'):
                    ET.fromstring(contenu)
                sim.maj_job(j['Id'], JobState='Completed', Message='Preview completed successfully.',
                            MessageId='SYS081')
            else:
                pris = P.scp_importer(sim, contenu, agent)
                arret = corps.get('ShutdownType', 'Graceful')
                etat_hote = corps.get('HostPowerState', 'On')
                if sim.etat['bios_pending'] and arret != 'NoReboot':
                    try:
                        if _on(sim):
                            sim.reset('ForceRestart' if arret == 'Forced' else 'GracefulRestart', agent)
                        elif etat_hote == 'On':
                            sim.reset('On', agent)
                    except ErreurBmc:
                        sim.reset('ForceRestart', agent)
                sim.maj_job(j['Id'], JobState='Completed',
                            Message=f'Successfully imported and applied Server Configuration Profile ({len(pris)} '
                                    f'attributes).', MessageId='SYS053')
        except ErreurBmc as e:
            sim.maj_job(j['Id'], JobState='Failed', Message=e.message, MessageId='SYS055')
        return 202, None, {'Location': f'/redfish/v1/TaskService/Tasks/{j["Id"]}'}
    if p == f'{MGR}/Actions/Oem/EID_674_Manager.ExportSystemConfiguration':
        sp = corps.get('ShareParameters') or {}
        cible = (sp.get('Target') or 'ALL')
        cible = 'ALL' if isinstance(cible, list) else cible.upper()
        contenu = P.scp_exporter(sim, 'IDRAC' if cible == 'IDRAC' else 'BIOS' if cible == 'BIOS' else 'ALL')
        j = sim.creer_job('Export Configuration', 'SystemConfigurationProfile', etat='Running')
        sim.maj_job(j['Id'], JobState='Completed', Message='Successfully exported Server Configuration Profile',
                    MessageId='SYS043', scp_contenu=contenu)
        return 202, None, {'Location': f'/redfish/v1/TaskService/Tasks/{j["Id"]}'}
    if p in (f'{SYS}/LogServices/Sel/Actions/LogService.ClearLog', f'{MGR}/LogServices/Sel/Actions/LogService.ClearLog'):
        sim.effacer_sel(agent)
        return 204, None, {}
    if p == f'{MGR}/Actions/Manager.Reset':
        sim.lc('RAC0182', 'The iDRAC firmware was rebooted (simulated: the service stays available).', agent=agent)
        return 204, None, {}
    if p == f'{SYS}/Bios/Actions/Bios.ResetBios':
        sim.etat['bios'] = {}
        sim.etat['bios_pending'] = {}
        sim.sauver()
        sim.lc('BIOS003', 'BIOS reset to default settings requested.', agent=agent)
        return 200, {'@Message.ExtendedInfo': [{'MessageId': 'Base.1.12.Success',
                                                'Message': 'Successfully Completed Request'}]}, {}
    raise NonImplemente(p)


def modifier(sim, p: str, corps: dict, agent: str) -> tuple[int, dict | None, dict]:
    p = p.rstrip('/')
    if p == SYS:
        inconnus = [k for k in corps if k not in ('Boot', 'IndicatorLED', 'LocationIndicatorActive', 'AssetTag')]
        if inconnus:
            raise ErreurBmc(f'The property {inconnus[0]} is a read only property and cannot be assigned a value.',
                            'Base.1.12.PropertyNotWritable', 400, [inconnus[0]])
        b = corps.get('Boot') or {}
        if b:
            permis = ('BootSourceOverrideTarget', 'BootSourceOverrideEnabled', 'BootSourceOverrideMode',
                      'UefiTargetBootSourceOverride', 'BootOrder')
            for k in b:
                if k not in permis:
                    raise ErreurBmc(f'The property {k} is a read only property and cannot be assigned a value.',
                                    'Base.1.12.PropertyNotWritable', 400, [k])
            if 'BootSourceOverrideTarget' in b or 'BootSourceOverrideEnabled' in b or 'BootSourceOverrideMode' in b:
                sim.regler_demarrage(b.get('BootSourceOverrideTarget'), b.get('BootSourceOverrideEnabled'),
                                     b.get('BootSourceOverrideMode'), agent)
        if 'IndicatorLED' in corps or 'LocationIndicatorActive' in corps:
            on = corps.get('LocationIndicatorActive', corps.get('IndicatorLED') in ('Lit', 'Blinking'))
            sim.etat['identify'] = bool(on)
            sim.sauver()
        return 200, msg_succes(), {}
    if p == f'{SYS}/Bios/Settings':
        attrs = corps.get('Attributes')
        if not isinstance(attrs, dict) or not attrs:
            raise ErreurBmc('The request body is missing the Attributes property.', 'Base.1.12.PropertyMissing',
                            400, ['Attributes'])
        sim.regler_bios(attrs, agent)
        rep = {}
        if (corps.get('@Redfish.SettingsApplyTime') or {}).get('ApplyTime') == 'Immediate':
            j = sim.creer_job('ConfigBIOS:BIOS.Setup.1-1', 'BIOSConfiguration', cible=f'{SYS}/Bios/Settings')
            if _on(sim):
                sim.reset('ForceRestart', agent)
            rep = {'Location': f'{MGR}/Jobs/{j["Id"]}'}
        return (202 if rep else 200), msg_succes(), rep
    systeme = ('/redfish/v1/Managers/System.Embedded.1/Attributes', f'{MGR}/Oem/Dell/DellAttributes/System.Embedded.1',
               '/redfish/v1/Managers/LifecycleController.Embedded.1/Attributes',
               f'{MGR}/Oem/Dell/DellAttributes/LifecycleController.Embedded.1')
    if p in (f'{MGR}/Attributes', f'{MGR}/Oem/Dell/DellAttributes/iDRAC.Embedded.1') + systeme:
        attrs = corps.get('Attributes')
        if not isinstance(attrs, dict) or not attrs:
            raise ErreurBmc('The request body is missing the Attributes property.', 'Base.1.12.PropertyMissing',
                            400, ['Attributes'])
        if p in systeme:              # attributs System / LC : présentés, non modifiables dans la simulation
            k = next(iter(attrs))
            connus = P.attributs_systeme(sim) | P.attributs_lc(sim)
            if k in connus:
                raise ErreurBmc(f'The property {k} is a read only property and cannot be assigned a value.',
                                'Base.1.12.PropertyNotWritable', 400, [k])
            raise ErreurBmc(f'The property {k} is not in the list of valid properties for the resource.',
                            'Base.1.12.PropertyUnknown', 400, [k])
        for k, v in attrs.items():
            sim.attr_set(k, str(v), agent)
        return 200, msg_succes(), {}
    m = re.fullmatch(r'/redfish/v1/AccountService/Accounts/(\d+)', p)
    if m:
        return modifier_compte(sim, int(m.group(1)), corps, agent)
    if p == '/redfish/v1/SessionService':
        return 200, msg_succes(), {}
    for emp, chemin in P.emplacements_media(sim).items():
        if p == chemin:
            if corps.get('Image') is None and corps.get('Inserted') is False:
                sim.ejecter(emp, agent)
            elif corps.get('Image'):
                sim.inserer(emp, corps['Image'], corps.get('UserName') or '', corps.get('Password') or '', '', agent)
            return 200, msg_succes(), {}
    raise NonImplemente(p)


def modifier_compte(sim, n: int, corps: dict, agent: str, permis_oem: tuple = ()):
    """Création / modification / suppression (UserName vide) du compte de l'emplacement n, commune aux familles."""
    from . import configfile as cf
    lo, hi = sim.persona.slots
    if not lo <= n <= hi:
        raise sim.erreur('compte_reserve', n)
    permis = ('UserName', 'Password', 'RoleId', 'Enabled', 'Locked') + permis_oem
    for k in corps:
        if k not in permis:
            raise ErreurBmc(f'The property {k} is a read only property and cannot be assigned a value.',
                            'Base.1.12.PropertyNotWritable', 400, [k])
    cfg, sec = sim.app.copie()
    b = next(x for x in cfg.bmcs if x.id == sim.id)
    a = next((x for x in b.accounts if x.slot == n), None)
    ancien_nom = a.username if a else None
    if a is None:
        if not corps.get('UserName') or not corps.get('Password'):
            raise ErreurBmc('UserName and Password are required to create an account.', 'Base.1.12.PropertyMissing',
                            400, ['UserName'])
        a = cf.BmcAccount(slot=n, username=corps['UserName'], role=corps.get('RoleId', 'ReadOnly'),
                          enabled=corps.get('Enabled', True))
        b.accounts.append(a)
    else:
        if 'UserName' in corps:
            if corps['UserName'] == '':
                b.accounts.remove(a)
                sec.bmc_passwords.get(sim.id, {}).pop(a.username, None)
                sim.app.enregistrer(cfg, sec, f'bmc:{sim.id}:{agent}', 'bmc.compte.supprime', {'slot': n})
                return 200, msg_succes(), {}
            a.username = corps['UserName']
        if 'RoleId' in corps:
            if corps['RoleId'] not in ('Administrator', 'Operator', 'ReadOnly', 'None'):
                raise ErreurBmc(f'The value {corps["RoleId"]} for the property RoleId is not in the list of acceptable '
                                f'values.', 'Base.1.12.PropertyValueNotInList', 400, [corps['RoleId'], 'RoleId'])
            a.role = corps['RoleId']
        if 'Enabled' in corps:
            a.enabled = bool(corps['Enabled'])
    mdps = sec.bmc_passwords.setdefault(sim.id, {})
    if ancien_nom and ancien_nom != a.username and ancien_nom in mdps:
        mdps[a.username] = mdps.pop(ancien_nom)
    if 'Password' in corps:
        try:
            cf.verifier_mdp_bmc(str(corps['Password']))
        except ValueError:
            raise sim.erreur('mdp_regle') from None
        mdps[a.username] = str(corps['Password'])
    try:
        sim.app.enregistrer(cfg, sec, f'bmc:{sim.id}:{agent}', 'bmc.compte.modifie', {'slot': n})
    except ValueError as e:
        raise ErreurBmc(str(e), 'Base.1.12.PropertyValueConflict', 400) from None
    sim.lc('USR0002', f'User account {n} ({a.username}) modified.', categorie='Audit', agent=agent)
    return 200, msg_succes(), {}


def msg_succes() -> dict:
    return {'@Message.ExtendedInfo': [{'MessageId': 'Base.1.12.Success', 'Message': 'Successfully Completed Request',
                                       'MessageArgs': [], 'Severity': 'OK', 'Resolution': 'None'}]}


# ============================================================================================ $metadata
def metadata() -> str:
    ns = ['ServiceRoot', 'ComputerSystem', 'ComputerSystemCollection', 'Manager', 'ManagerCollection', 'Chassis',
          'ChassisCollection', 'VirtualMedia', 'VirtualMediaCollection', 'Bios', 'SessionService', 'Session',
          'SessionCollection', 'AccountService', 'ManagerAccount', 'ManagerAccountCollection', 'Role',
          'RoleCollection', 'TaskService', 'Task', 'TaskCollection', 'EventService', 'UpdateService',
          'SoftwareInventory', 'SoftwareInventoryCollection', 'LicenseService', 'License', 'LicenseCollection',
          'LogService', 'LogServiceCollection', 'LogEntry', 'LogEntryCollection', 'Processor',
          'ProcessorCollection', 'Memory', 'MemoryCollection', 'Storage', 'StorageCollection', 'Drive',
          'Volume', 'VolumeCollection', 'EthernetInterface', 'EthernetInterfaceCollection',
          'ManagerNetworkProtocol', 'Thermal', 'Power', 'Sensor', 'SensorCollection', 'SecureBoot', 'BootOption',
          'BootOptionCollection', 'Certificate', 'CertificateCollection', 'CertificateService',
          'CertificateLocations', 'MessageRegistryFileCollection', 'JsonSchemaFileCollection',
          'EventDestinationCollection', 'NetworkInterfaceCollection', 'SimpleStorageCollection',
          'SerialInterfaceCollection', 'NetworkAdapterCollection', 'PCIeDeviceCollection', 'FabricCollection',
          'AttributeRegistry']
    refs = '\n'.join(f'  <edmx:Reference Uri="http://redfish.dmtf.org/schemas/v1/{n}_v1.xml">\n'
                     f'    <edmx:Include Namespace="{n}"/>\n  </edmx:Reference>' for n in ns)
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<edmx:Edmx xmlns:edmx="http://docs.oasis-open.org/odata/ns/edmx" Version="4.0">\n'
            f'{refs}\n'
            '  <edmx:DataServices>\n    <Schema xmlns="http://docs.oasis-open.org/odata/ns/edm" Namespace="Service">\n'
            '      <EntityContainer Name="Service" Extends="ServiceRoot.v1_15_0.ServiceContainer"/>\n'
            '    </Schema>\n  </edmx:DataServices>\n</edmx:Edmx>\n')


def supprimer(sim, p: str, agent: str) -> int:
    """DELETE (hors sessions, traitées par l'application) : tâches de la Job Queue."""
    m = re.fullmatch(_e(MGR) + r'/Jobs/(JID_\w+)', p.rstrip('/'))
    if m:
        sim.supprimer_job(m.group(1), agent)
        return 200
    raise NonImplemente(p)


def session_rf(sim, loc: str, sid: str) -> dict:
    return r_session(sim, loc, sid)


__all__ = ['lire', 'poster', 'modifier', 'supprimer', 'session_rf', 'NonImplemente', 'erreur_json', 'metadata',
           'VERSION']
