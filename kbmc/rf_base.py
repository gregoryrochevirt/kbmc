"""Arbre Redfish générique (DMTF) des familles HPE et Lenovo : ressources construites à la demande depuis le modèle
du serveur simulé (état réel de la VM, média virtuel, journaux, comptes), routage, écritures communes.

Chaque famille (kbmc.rf_hpe, kbmc.rf_lenovo) dérive la classe `Arbre`, nomme ses identifiants (processeurs,
barrettes, contrôleur, journaux, emplacements de média) et ajoute ses propriétés et actions OEM.
"""
from __future__ import annotations

import re
import time

from .engine import ErreurBmc, maintenant_iso
from .redfish import NonImplemente, coll, erreur_json, modifier_compte, msg_succes, ok_status, ref, res  # noqa: F401
from .personas import dell as _dell

__all__ = ['Arbre', 'NonImplemente', 'erreur_json']


def _sh(s: str) -> str:
    import hashlib
    return hashlib.sha256(s.encode()).hexdigest()


class Arbre:
    SYS = '/redfish/v1/Systems/1'
    MGR = '/redfish/v1/Managers/1'
    CHS = '/redfish/v1/Chassis/1'
    BIOS_SETTINGS = 'Settings'                 # Bios/Settings (HPE) | Bios/Pending (Lenovo)
    CTRL = 'RAID.1'
    JOURNAUX_SYS: dict[str, str] = {}          # nom → type du journal de l'appliance ('sel' | 'lc')
    JOURNAUX_MGR: dict[str, str] = {}
    EFFACABLES: tuple = ()
    RESET_SYS = ('On', 'ForceOff', 'GracefulShutdown', 'ForceRestart', 'Nmi', 'PushPowerButton')
    CIBLES = ('None', 'Cd', 'Hdd', 'Pxe', 'BiosSetup', 'Usb', 'UefiTarget')
    OEM = 'Oem'

    def __init__(self):
        self.routes: dict[str, object] = {}
        self.motifs: list[tuple[re.Pattern, object]] = []
        self.construire()

    # ---------------------------------------------------------------- outils
    def r(self, p, f):
        self.routes[p.lower()] = f

    def m(self, motif, f):
        self.motifs.append((re.compile(motif, re.I), f))

    def medias(self, sim) -> dict:
        """identifiant Redfish de l'emplacement → emplacement de l'appliance ('1' = CD de la VM) ou None."""
        return {'1': '1'}

    def chemin_media(self, i: str) -> str:
        return f'{self.MGR}/VirtualMedia/{i}'

    def apres(self, sim, d):
        """Post-traitement d'une ressource rendue (barre oblique finale d'iLO 5, par exemple)."""
        return d

    # ---------------------------------------------------------------- lecture
    def lire(self, sim, p: str) -> dict:
        p = p.rstrip('/') or '/redfish/v1'
        if p == '/redfish':
            return {'v1': '/redfish/v1/'}
        f = self.routes.get(p.lower())
        if f:
            return self.apres(sim, f(sim, p))
        for motif, fonc in self.motifs:
            mm = motif.fullmatch(p)
            if mm:
                return self.apres(sim, fonc(sim, p, *mm.groups()))
        raise NonImplemente(p)

    def construire(self):
        S, M, C = self.SYS, self.MGR, self.CHS
        for p, f in (('/redfish/v1', self.racine), ('/redfish/v1/odata', self.odata),
                     ('/redfish/v1/Systems', self.systemes), (S, self.systeme), (f'{S}/Bios', self.bios),
                     (f'{S}/Bios/{self.BIOS_SETTINGS}', self.bios_attente), (f'{S}/Processors', self.processeurs),
                     (f'{S}/Memory', self.memoires), (f'{S}/EthernetInterfaces', self.cartes),
                     (f'{S}/Storage', self.stockages), (f'{S}/Storage/{self.CTRL}', self.stockage),
                     (f'{S}/Storage/{self.CTRL}/Volumes', self.volumes),
                     (f'{S}/LogServices', self.journaux_sys), (f'{S}/SecureBoot', self.secureboot),
                     (f'{S}/BootOptions', self.bootoptions),
                     ('/redfish/v1/Managers', self.managers), (M, self.manager),
                     (f'{M}/EthernetInterfaces', self.mgr_cartes), (f'{M}/NetworkProtocol', self.protocoles),
                     (f'{M}/LogServices', self.journaux_mgr), (f'{M}/VirtualMedia', self.medias_coll),
                     ('/redfish/v1/Chassis', self.chassis_coll), (C, self.chassis), (f'{C}/Thermal', self.thermal),
                     (f'{C}/Power', self.power),
                     ('/redfish/v1/SessionService', self.sessionservice),
                     ('/redfish/v1/SessionService/Sessions', self.sessions),
                     ('/redfish/v1/AccountService', self.accountservice),
                     ('/redfish/v1/AccountService/Accounts', self.comptes),
                     ('/redfish/v1/AccountService/Roles', self.roles),
                     ('/redfish/v1/TaskService', self.taskservice), ('/redfish/v1/TaskService/Tasks', self.taches),
                     ('/redfish/v1/EventService', self.eventservice),
                     ('/redfish/v1/EventService/Subscriptions', self.abonnements),
                     ('/redfish/v1/UpdateService', self.updateservice),
                     ('/redfish/v1/UpdateService/FirmwareInventory', self.firmwares),
                     ('/redfish/v1/Registries', self.registres), ('/redfish/v1/JsonSchemas', self.schemas_json)):
            self.r(p, f)
        e = re.escape
        self.m(e(S) + r'/Processors/(\w+)', self.processeur)
        self.m(e(S) + r'/Memory/(\w+)', self.memoire)
        self.m(e(S) + r'/EthernetInterfaces/(\w+)', self.carte)
        self.m(e(S) + r'/Storage/' + e(self.CTRL) + r'/Drives/(\w+)', self.disque)
        self.m(e(S) + r'/BootOptions/(Boot\d{4})', self.bootoption)
        self.m(r'(' + e(S) + '|' + e(M) + r')/LogServices/(\w+)', self.journal)
        self.m(r'(' + e(S) + '|' + e(M) + r')/LogServices/(\w+)/Entries', self.entrees)
        self.m(r'(' + e(S) + '|' + e(M) + r')/LogServices/(\w+)/Entries/(\d+)', self.entree)
        self.m(e(M) + r'/VirtualMedia/(\w+)', self.media)
        self.m(e(M) + r'/EthernetInterfaces/(\w+)', self.mgr_carte)
        self.m(r'/redfish/v1/SessionService/Sessions/(\w+)', self.session)
        self.m(r'/redfish/v1/AccountService/Accounts/(\d+)', self.compte)
        self.m(r'/redfish/v1/AccountService/Roles/(\w+)', self.role)
        self.m(r'/redfish/v1/UpdateService/FirmwareInventory/([\w.-]+)', self.firmware)
        self.m(r'/redfish/v1/TaskService/Tasks/(\w+)', self.tache)
        self.m(r'/redfish/v1/Registries/([\w.]+)', self.registre)

    # ---------------------------------------------------------------- service racine
    def racine(self, sim, p):
        P = sim.persona
        return res('/redfish/v1', 'ServiceRoot', 'v1_13_0', Id='RootService', Name='Root Service',
                   RedfishVersion=P.rv, UUID=sim.uuid_service, Vendor=P.editeur, Product=self.produit(sim),
                   ProtocolFeaturesSupported={'ExpandQuery': {'ExpandAll': True, 'Levels': True, 'Links': True,
                                                              'MaxLevels': 1, 'NoLinks': True},
                                              'SelectQuery': True, 'FilterQuery': False, 'OnlyMemberQuery': True},
                   Systems=ref('/redfish/v1/Systems'), Managers=ref('/redfish/v1/Managers'),
                   Chassis=ref('/redfish/v1/Chassis'), SessionService=ref('/redfish/v1/SessionService'),
                   AccountService=ref('/redfish/v1/AccountService'), TaskService=ref('/redfish/v1/TaskService'),
                   EventService=ref('/redfish/v1/EventService'), UpdateService=ref('/redfish/v1/UpdateService'),
                   Registries=ref('/redfish/v1/Registries'), JsonSchemas=ref('/redfish/v1/JsonSchemas'),
                   Links={'Sessions': ref('/redfish/v1/SessionService/Sessions')})

    def produit(self, sim):
        return sim.persona.produit

    def odata(self, sim, p):
        svc = ['Systems', 'Chassis', 'Managers', 'AccountService', 'SessionService', 'TaskService', 'EventService',
               'UpdateService', 'Registries', 'JsonSchemas']
        return {'@odata.context': '/redfish/v1/$metadata',
                'value': [{'name': s, 'kind': 'Singleton', 'url': f'/redfish/v1/{s}'} for s in svc]}

    # ---------------------------------------------------------------- système
    def systemes(self, sim, p):
        return coll(p, 'ComputerSystemCollection', 'Computer System Collection', [self.SYS])

    def sockets(self, hw) -> int:
        return max(1, hw['vcpu'] // max(1, hw['coeurs_par_socket']))

    def systeme(self, sim, p):
        hw = sim.materiel()
        m = sim.fam.modele(sim)
        b = sim.etat['boot']
        return res(self.SYS, 'ComputerSystem', 'v1_17_0', Id='1', Name='Computer System', SystemType='Physical',
                   Manufacturer=sim.persona.fabricant, Model=sim.cfg.model, SerialNumber=sim.cfg.service_tag,
                   SKU=self.sku(sim), UUID=hw['uuid'], BiosVersion=self.version_bios(sim), HostName='',
                   PowerState=sim.alimentation(), IndicatorLED='Lit' if sim.etat.get('identify') else 'Off',
                   LocationIndicatorActive=bool(sim.etat.get('identify')), Status=ok_status(),
                   ProcessorSummary={'Count': self.sockets(hw), 'CoreCount': hw['vcpu'],
                                     'LogicalProcessorCount': hw['vcpu'], 'Model': m['cpu'], 'Status': ok_status()},
                   MemorySummary={'TotalSystemMemoryGiB': round(hw['memoire_mo'] / 1024, 2), 'Status': ok_status()},
                   TrustedModules=[{'InterfaceType': 'TPM2_0', 'Status': {'State': 'Disabled'}}],
                   Boot={'BootSourceOverrideEnabled': b['enabled'],
                         'BootSourceOverrideTarget': self.cible_vers(b['target']),
                         'BootSourceOverrideTarget@Redfish.AllowableValues': list(self.CIBLES),
                         'BootSourceOverrideMode': sim.mode_demarrage(),
                         'UefiTargetBootSourceOverride': b.get('uefi_target'),
                         'BootOrder': self.ordre_boot(sim), 'BootOptions': ref(f'{self.SYS}/BootOptions')},
                   Bios=ref(f'{self.SYS}/Bios'), Processors=ref(f'{self.SYS}/Processors'),
                   Memory=ref(f'{self.SYS}/Memory'), Storage=ref(f'{self.SYS}/Storage'),
                   EthernetInterfaces=ref(f'{self.SYS}/EthernetInterfaces'),
                   LogServices=ref(f'{self.SYS}/LogServices'), SecureBoot=ref(f'{self.SYS}/SecureBoot'),
                   Links={'Chassis': [ref(self.CHS)], 'ManagedBy': [ref(self.MGR)]},
                   Actions={'#ComputerSystem.Reset': {'target': f'{self.SYS}/Actions/ComputerSystem.Reset',
                                                      'ResetType@Redfish.AllowableValues': list(self.RESET_SYS)}})

    def sku(self, sim):
        return sim.cfg.service_tag

    def version_bios(self, sim):
        return sim.cfg.bios_version

    def cible_vers(self, t):
        """Cible de démarrage de l'appliance → nom de la famille (identique par défaut)."""
        return t

    def cible_depuis(self, t):
        return {'Usb': 'Cd'}.get(t, t)

    def ordre_boot(self, sim) -> list[str]:
        hw = sim.materiel()
        o = (['Boot0000'] if hw['disques'] else []) + ['Boot0001'] + (['Boot0002'] if hw['cartes'] else [])
        return o

    def noms_boot(self):
        return {'Boot0000': 'Hard Drive', 'Boot0001': 'Virtual CD/DVD', 'Boot0002': 'Network (PXE IPv4)'}

    def bootoptions(self, sim, p):
        return coll(p, 'BootOptionCollection', 'Boot Option Collection',
                    [f'{p}/{x}' for x in self.ordre_boot(sim)])

    def bootoption(self, sim, p, n):
        if n not in self.ordre_boot(sim):
            raise NonImplemente(p)
        return res(p, 'BootOption', 'v1_0_4', Id=n, Name='Boot Option', BootOptionReference=n,
                   BootOptionEnabled=True, DisplayName=self.noms_boot()[n])

    # ---------------------------------------------------------------- BIOS
    def bios(self, sim, p):
        return res(p, 'Bios', 'v1_2_0', Id='Bios', Name='BIOS Current Settings',
                   AttributeRegistry=self.registre_bios(sim),
                   Attributes=dict(sim.bios(), **sim.fam.bios_informations(sim)),
                   Actions={'#Bios.ResetBios': {'target': f'{self.SYS}/Bios/Actions/Bios.ResetBios'},
                            '#Bios.ChangePassword': {'target': f'{self.SYS}/Bios/Actions/Bios.ChangePassword'}},
                   **{'@Redfish.Settings': {'@odata.type': '#Settings.v1_3_0.Settings',
                                            'SettingsObject': ref(f'{self.SYS}/Bios/{self.BIOS_SETTINGS}'),
                                            'SupportedApplyTimes': ['OnReset']}})

    def bios_attente(self, sim, p):
        a = dict(sim.bios(), **sim.etat['bios_pending'])
        return res(p, 'Bios', 'v1_2_0', Id=self.BIOS_SETTINGS, Name='BIOS Pending Settings',
                   AttributeRegistry=self.registre_bios(sim), Attributes=a)

    def registre_bios(self, sim):
        return 'BiosAttributeRegistry.v1_0_0'

    def registre_bios_contenu(self, sim, p):
        ent = []
        for k, r in sim.fam.BIOS_REGISTRE.items():
            e = {'AttributeName': k, 'DisplayName': r['nom'], 'ReadOnly': bool(r.get('lecture_seule')),
                 'Type': 'Enumeration' if 'valeurs' in r else 'String', 'MenuPath': './' + r['groupe']}
            if 'valeurs' in r:
                e['Value'] = [{'ValueName': v, 'ValueDisplayName': v} for v in r['valeurs']]
            ent.append(e)
        menus = [{'MenuName': g, 'DisplayName': n, 'MenuPath': './' + g} for g, n in sim.fam.GROUPES_BIOS.items()]
        return res(p, 'AttributeRegistry', 'v1_3_0', Id=self.registre_bios(sim), Name='BIOS Attribute Registry',
                   Language='en', OwningEntity=sim.persona.editeur, RegistryVersion='1.0.0',
                   RegistryEntries={'Attributes': ent, 'Menus': menus})

    # ---------------------------------------------------------------- processeurs, mémoire
    def ids_cpu(self, sim) -> list[str]:
        return [str(i + 1) for i in range(self.sockets(sim.materiel()))]

    def processeurs(self, sim, p):
        return coll(p, 'ProcessorCollection', 'Processors Collection', [f'{p}/{i}' for i in self.ids_cpu(sim)])

    def processeur(self, sim, p, i):
        ids = self.ids_cpu(sim)
        if i not in ids:
            raise NonImplemente(p)
        hw = sim.materiel()
        m = sim.fam.modele(sim)
        c = hw['coeurs_par_socket']
        return res(p, 'Processor', 'v1_11_0', Id=i, Name='Processors', Socket=self.nom_socket(ids.index(i)),
                   Manufacturer='Intel(R) Corporation', Model=m['cpu'], ProcessorType='CPU',
                   ProcessorArchitecture='x86', InstructionSet='x86-64', TotalCores=c, TotalEnabledCores=c,
                   TotalThreads=c, MaxSpeedMHz=m['cpu_vitesse'] + 1400, Status=ok_status())

    def nom_socket(self, n: int) -> str:
        return f'Proc {n + 1}'

    def ids_dimm(self, sim) -> list[tuple[str, int, str]]:
        """(identifiant Redfish, Mio, emplacement affiché)."""
        d = _dell.dimms(sim.materiel()['memoire_mo'])
        return [(str(i + 1), mo, f'DIMM {i + 1}') for i, mo in enumerate(d)]

    def memoires(self, sim, p):
        return coll(p, 'MemoryCollection', 'Memory Collection', [f'{p}/{i}' for i, _, _ in self.ids_dimm(sim)])

    def memoire(self, sim, p, i):
        x = next((d for d in self.ids_dimm(sim) if d[0] == i), None)
        if x is None:
            raise NonImplemente(p)
        m = sim.fam.modele(sim)
        return res(p, 'Memory', 'v1_7_1', Id=i, Name=x[2], DeviceLocator=x[2], CapacityMiB=x[1],
                   MemoryDeviceType='DDR5' if m['dimm_vitesse'] >= 4800 else 'DDR4', MemoryType='DRAM',
                   OperatingSpeedMhz=m['dimm_vitesse'], Manufacturer='Samsung', PartNumber='M393A2K43DB3-CWE',
                   SerialNumber=_sh(sim.id + i)[:8].upper(), RankCount=2, BaseModuleType='RDIMM',
                   ErrorCorrection='MultiBitECC', Status=ok_status())

    # ---------------------------------------------------------------- stockage
    def stockages(self, sim, p):
        return coll(p, 'StorageCollection', 'Storage Collection', [f'{p}/{self.CTRL}'])

    def disques(self, sim) -> list[dict]:
        return [{'id': str(i), 'octets': d['octets'], 'naa': _dell.naa_disque(d['uuid']),
                 'serie': 'S' + _sh(d['uuid'] or str(i))[:13].upper(), 'n': i}
                for i, d in enumerate(sim.materiel()['disques'])]

    def nom_controleur(self, sim) -> str:
        m = sim.fam.modele(sim)
        return m.get('sa') or m.get('raid') or 'RAID Controller'

    def stockage(self, sim, p):
        ds = self.disques(sim)
        n = self.nom_controleur(sim)
        return res(p, 'Storage', 'v1_9_0', Id=self.CTRL, Name=n, Drives=[ref(f'{p}/Drives/{d["id"]}') for d in ds],
                   **{'Drives@odata.count': len(ds)}, Volumes=ref(f'{p}/Volumes'), Status=ok_status(),
                   StorageControllers=[{'@odata.id': f'{p}#/StorageControllers/0', 'MemberId': '0', 'Name': n,
                                        'Model': n, 'Manufacturer': sim.persona.editeur, 'FirmwareVersion': '52.24.3',
                                        'SupportedControllerProtocols': ['PCIe'],
                                        'SupportedDeviceProtocols': ['SAS', 'SATA'], 'Status': ok_status()}])

    def volumes(self, sim, p):
        return coll(p, 'VolumeCollection', 'Volume Collection', [])

    def disque(self, sim, p, did):
        d = next((x for x in self.disques(sim) if x['id'] == did), None)
        if d is None:
            raise NonImplemente(p)
        return res(p, 'Drive', 'v1_7_0', Id=did, Name=f'Drive {d["n"]}', CapacityBytes=d['octets'], MediaType='SSD',
                   Protocol='SAS', Manufacturer='SAMSUNG', Model='MZILT960HBHQ', Revision='HPD7',
                   SerialNumber=d['serie'], BlockSizeBytes=512, Status=ok_status(),
                   PhysicalLocation={'PartLocation': {'LocationOrdinalValue': d['n'], 'LocationType': 'Bay',
                                                      'ServiceLabel': f'Bay {d["n"] + 1}'}},
                   Identifiers=[{'DurableNameFormat': 'NAA', 'DurableName': d['naa']}] if d['naa'] else [])

    # ---------------------------------------------------------------- cartes réseau du système
    def cartes_liste(self, sim):
        return [{'id': str(i + 1), **c} for i, c in enumerate(sim.materiel()['cartes'])]

    def cartes(self, sim, p):
        return coll(p, 'EthernetInterfaceCollection', 'Ethernet Interface Collection',
                    [f'{p}/{c["id"]}' for c in self.cartes_liste(sim)])

    def carte(self, sim, p, cid):
        c = next((x for x in self.cartes_liste(sim) if x['id'] == cid), None)
        if c is None:
            raise NonImplemente(p)
        mac = c['mac'].upper()
        return res(p, 'EthernetInterface', 'v1_4_1', Id=cid, Name=f'{sim.fam.modele(sim)["nic"]} Port {cid}',
                   MACAddress=mac, PermanentMACAddress=mac, LinkStatus='LinkUp' if c['connecte'] else 'LinkDown',
                   SpeedMbps=1000, FullDuplex=True, InterfaceEnabled=True, Status=ok_status(), IPv4Addresses=[])

    # ---------------------------------------------------------------- journaux
    def journaux_sys(self, sim, p):
        return coll(p, 'LogServiceCollection', 'Log Service Collection', [f'{p}/{n}' for n in self.JOURNAUX_SYS])

    def journaux_mgr(self, sim, p):
        return coll(p, 'LogServiceCollection', 'Log Service Collection', [f'{p}/{n}' for n in self.JOURNAUX_MGR])

    def type_journal(self, base, nom):
        d = self.JOURNAUX_SYS if base.lower() == self.SYS.lower() else self.JOURNAUX_MGR
        k = next((x for x in d if x.lower() == nom.lower()), None)
        return (k, d[k]) if k else (None, None)

    def journal(self, sim, p, base, nom):
        k, t = self.type_journal(base, nom)
        if not k:
            raise NonImplemente(p)
        a = {'#LogService.ClearLog': {'target': f'{p}/Actions/LogService.ClearLog'}} if k in self.EFFACABLES else {}
        return res(p, 'LogService', 'v1_1_0', Id=k, Name=self.nom_journal(k), OverWritePolicy='WrapsWhenFull',
                   MaxNumberOfRecords=1024, ServiceEnabled=True, DateTime=maintenant_iso(),
                   Entries=ref(f'{p}/Entries'), Actions=a, Status=ok_status())

    def nom_journal(self, k):
        return k

    def entree_rf(self, sim, p, e, t):
        return res(f'{p}/{e["id"]}', 'LogEntry', 'v1_4_0', Id=str(e['id']), Name='Log Entry',
                   Created=maintenant_iso(e['ts']), EntryType='SEL' if t == 'sel' else 'Oem', Message=e['message'],
                   MessageId=self.msgid_journal(e), Severity={'Informational': 'OK', 'Warning': 'Warning',
                                                              'Critical': 'Critical'}.get(e['severite'], 'OK'))

    def msgid_journal(self, e):
        return e['msgid']

    def entrees(self, sim, p, base, nom):
        k, t = self.type_journal(base, nom)
        if not k:
            raise NonImplemente(p)
        ent = sim.entrees(t, 200)
        r = coll(p, 'LogEntryCollection', 'Log Entry Collection', [])
        r['Members'] = [self.entree_rf(sim, p, e, t) for e in ent]
        r['Members@odata.count'] = len(ent)
        return r

    def entree(self, sim, p, base, nom, eid):
        k, t = self.type_journal(base, nom)
        if k:
            for e in sim.entrees(t, 5000):
                if str(e['id']) == eid:
                    return self.entree_rf(sim, p.rsplit('/', 1)[0], e, t)
        raise NonImplemente(p)

    def secureboot(self, sim, p):
        try:
            on = sim.materiel()['secure_boot']
        except ErreurBmc:
            on = False
        return res(p, 'SecureBoot', 'v1_0_0', Id='SecureBoot', Name='UEFI Secure Boot', SecureBootEnable=on,
                   SecureBootCurrentBoot='Enabled' if on else 'Disabled', SecureBootMode='DeployedMode')

    # ---------------------------------------------------------------- manager, média virtuel
    def managers(self, sim, p):
        return coll(p, 'ManagerCollection', 'Manager Collection', [self.MGR])

    def manager(self, sim, p):
        return res(self.MGR, 'Manager', 'v1_5_1', Id='1', Name='Manager', ManagerType='BMC',
                   Model=sim.persona.nom, FirmwareVersion=sim.cfg.firmware, UUID=sim.uuid_service,
                   DateTime=maintenant_iso(), DateTimeLocalOffset='+01:00', Status=ok_status(), PowerState='On',
                   EthernetInterfaces=ref(f'{self.MGR}/EthernetInterfaces'),
                   NetworkProtocol=ref(f'{self.MGR}/NetworkProtocol'), LogServices=ref(f'{self.MGR}/LogServices'),
                   VirtualMedia=ref(f'{self.MGR}/VirtualMedia'),
                   GraphicalConsole={'ConnectTypesSupported': ['KVMIP'], 'MaxConcurrentSessions': 6,
                                     'ServiceEnabled': True},
                   SerialConsole={'ConnectTypesSupported': ['SSH', 'IPMI'], 'MaxConcurrentSessions': 1,
                                  'ServiceEnabled': True},
                   CommandShell={'ConnectTypesSupported': ['SSH'], 'MaxConcurrentSessions': 4,
                                 'ServiceEnabled': sim.cfg.services.ssh},
                   Links={'ManagerForServers': [ref(self.SYS)], 'ManagerForChassis': [ref(self.CHS)],
                          'ManagerInChassis': ref(self.CHS)},
                   Actions={'#Manager.Reset': {'target': f'{self.MGR}/Actions/Manager.Reset',
                                               'ResetType@Redfish.AllowableValues': ['GracefulRestart']}})

    def mgr_cartes(self, sim, p):
        return coll(p, 'EthernetInterfaceCollection', 'Manager Network Interfaces', [f'{p}/1'])

    def mgr_carte(self, sim, p, i):
        if i != '1':
            raise NonImplemente(p)
        a = sim.fam.attributs_bmc(sim)
        c = sim.cfg.network
        return res(p, 'EthernetInterface', 'v1_4_1', Id='1', Name='Manager Dedicated Network Interface',
                   MACAddress=a['mac'].upper(), PermanentMACAddress=a['mac'].upper(), HostName=c.hostname,
                   FQDN=c.hostname, SpeedMbps=1000, FullDuplex=True, AutoNeg=True, InterfaceEnabled=True,
                   LinkStatus='LinkUp', Status=ok_status(), DHCPv4={'DHCPEnabled': False},
                   IPv4Addresses=[{'Address': a['ip'], 'SubnetMask': a['mask'], 'Gateway': a['gateway'],
                                   'AddressOrigin': 'Static'}], IPv4StaticAddresses=[], IPv6Addresses=[],
                   NameServers=[])

    def protocoles(self, sim, p):
        s = sim.cfg.services
        return res(p, 'ManagerNetworkProtocol', 'v1_4_0', Id='NetworkProtocol', Name='Manager Network Protocol',
                   HostName=sim.cfg.network.hostname, FQDN=sim.cfg.network.hostname, Status=ok_status(),
                   HTTPS={'ProtocolEnabled': s.https, 'Port': s.https_port}, HTTP={'ProtocolEnabled': True, 'Port': 80},
                   SSH={'ProtocolEnabled': s.ssh, 'Port': s.ssh_port},
                   IPMI={'ProtocolEnabled': s.ipmi_lan, 'Port': s.ipmi_port},
                   KVMIP={'ProtocolEnabled': True, 'Port': s.https_port},
                   VirtualMedia={'ProtocolEnabled': True, 'Port': s.https_port},
                   SNMP={'ProtocolEnabled': False, 'Port': 161}, SSDP={'ProtocolEnabled': False, 'Port': 1900},
                   Telnet={'ProtocolEnabled': False, 'Port': 23})

    def medias_coll(self, sim, p):
        return coll(p, 'VirtualMediaCollection', 'Virtual Media Services',
                    [self.chemin_media(i) for i in self.medias(sim)])

    def media(self, sim, p, i):
        k = next((x for x in self.medias(sim) if x.lower() == i.lower()), None)
        if k is None:
            raise NonImplemente(p)
        return self.media_rf(sim, self.chemin_media(k), k, self.medias(sim)[k])

    def types_media(self, k):
        return ['CD', 'DVD']

    def media_rf(self, sim, p, k, emp):
        m = sim.media(emp) if emp else {'inserted': False, 'etat': 'deconnecte', 'image': None, 'erreur': None,
                                         'connected_via': 'NotConnected', 'protocole': None, 'user': None}
        ins = bool(m['inserted']) and m['etat'] in ('connecte', 'telechargement', 'depot', 'montage')
        return res(p, 'VirtualMedia', 'v1_3_0', Id=k, Name='VirtualMedia', MediaTypes=self.types_media(k),
                   Image=m['image'] if ins else None,
                   ImageName=(m['image'] or '').replace('\\', '/').rsplit('/', 1)[-1] if ins else None,
                   Inserted=ins, WriteProtected=True, ConnectedVia='URI' if ins else 'NotConnected',
                   TransferProtocolType=m['protocole'] if ins and m['protocole'] in ('HTTP', 'HTTPS', 'NFS', 'CIFS')
                   else None, TransferMethod='Stream', Status={'State': 'Enabled', 'Health': 'OK' if not m['erreur']
                                                              else 'Warning'},
                   Actions={'#VirtualMedia.InsertMedia': {'target': f'{p}/Actions/VirtualMedia.InsertMedia'},
                            '#VirtualMedia.EjectMedia': {'target': f'{p}/Actions/VirtualMedia.EjectMedia'}})

    # ---------------------------------------------------------------- châssis
    def chassis_coll(self, sim, p):
        return coll(p, 'ChassisCollection', 'Chassis Collection', [self.CHS])

    def chassis(self, sim, p):
        return res(self.CHS, 'Chassis', 'v1_10_0', Id='1', Name='Computer System Chassis', ChassisType='RackMount',
                   Manufacturer=sim.persona.fabricant, Model=sim.cfg.model, SerialNumber=sim.cfg.service_tag,
                   SKU=self.sku(sim), PowerState=sim.alimentation(),
                   IndicatorLED='Lit' if sim.etat.get('identify') else 'Off', Status=ok_status(),
                   Thermal=ref(f'{self.CHS}/Thermal'), Power=ref(f'{self.CHS}/Power'),
                   Links={'ComputerSystems': [ref(self.SYS)], 'ManagedBy': [ref(self.MGR)]})

    def on(self, sim) -> bool:
        try:
            return sim.alimentation() == 'On'
        except ErreurBmc:
            return False

    TEMPS = [('01-Inlet Ambient', 22), ('02-CPU 1', 41), ('03-CPU 2', 40), ('04-P1 DIMM 1-6', 33),
             ('05-Chipset', 45), ('06-Exhaust', 34)]
    FANS = ['Fan 1', 'Fan 2', 'Fan 3', 'Fan 4', 'Fan 5', 'Fan 6']

    def thermal(self, sim, p):
        on = self.on(sim)
        t = [{'@odata.id': f'{p}#/Temperatures/{i}', 'MemberId': str(i), 'Name': n, 'SensorNumber': i + 1,
              'ReadingCelsius': v if on else 18 + i % 3, 'UpperThresholdCritical': 90, 'UpperThresholdFatal': 95,
              'Status': ok_status()} for i, (n, v) in enumerate(self.TEMPS)]
        f = [{'@odata.id': f'{p}#/Fans/{i}', 'MemberId': str(i), 'Name': n, 'Reading': (27 + i % 3) if on else 0,
              'ReadingUnits': 'Percent', 'Status': ok_status()} for i, n in enumerate(self.FANS)]
        return res(p, 'Thermal', 'v1_1_0', Id='Thermal', Name='Thermal', Temperatures=t, Fans=f)

    def conso(self, sim) -> int:
        return 186 if self.on(sim) else 12

    def power(self, sim, p):
        c = self.conso(sim)
        return res(p, 'Power', 'v1_3_0', Id='Power', Name='Power',
                   PowerControl=[{'@odata.id': f'{p}#/PowerControl/0', 'MemberId': '0', 'PowerCapacityWatts': 1600,
                                  'PowerConsumedWatts': c, 'PowerMetrics': {'AverageConsumedWatts': c,
                                                                            'MaxConsumedWatts': c + 40,
                                                                            'MinConsumedWatts': 12,
                                                                            'IntervalInMin': 20}}],
                   PowerSupplies=[{'@odata.id': f'{p}#/PowerSupplies/{i}', 'MemberId': str(i),
                                   'Name': f'Power Supply {i + 1}', 'PowerCapacityWatts': 800,
                                   'LineInputVoltage': 230, 'PowerSupplyType': 'AC', 'Status': ok_status()}
                                  for i in range(2)])

    # ---------------------------------------------------------------- sessions, comptes
    def sessionservice(self, sim, p):
        return res(p, 'SessionService', 'v1_1_3', Id='SessionService', Name='Session Service', ServiceEnabled=True,
                   SessionTimeout=1800, Sessions=ref('/redfish/v1/SessionService/Sessions'), Status=ok_status())

    def sessions(self, sim, p):
        return coll(p, 'SessionCollection', 'Session Collection',
                    [f'/redfish/v1/SessionService/Sessions/{s["id"]}' for s in sim.sessions.values()])

    def session(self, sim, p, sid):
        s = next((x for x in sim.sessions.values() if x['id'] == sid), None)
        if s is None:
            raise NonImplemente(p)
        return res(f'/redfish/v1/SessionService/Sessions/{sid}', 'Session', 'v1_0_0', Id=sid, Name='User Session',
                   UserName=s['user'])

    def accountservice(self, sim, p):
        return res(p, 'AccountService', 'v1_5_0', Id='AccountService', Name='Account Service', ServiceEnabled=True,
                   MinPasswordLength=1, MaxPasswordLength=20, AuthFailureLoggingThreshold=3,
                   AccountLockoutThreshold=0, Accounts=ref('/redfish/v1/AccountService/Accounts'),
                   Roles=ref('/redfish/v1/AccountService/Roles'), Status=ok_status())

    def slots_visibles(self, sim) -> list[int]:
        return sorted(a.slot for a in sim.cfg.accounts)

    def comptes(self, sim, p):
        return coll(p, 'ManagerAccountCollection', 'Accounts Collection',
                    [f'{p}/{n}' for n in self.slots_visibles(sim)])

    def compte(self, sim, p, n):
        n = int(n)
        if n not in self.slots_visibles(sim):
            raise NonImplemente(p)
        a = next((x for x in sim.cfg.accounts if x.slot == n), None)
        return res(f'/redfish/v1/AccountService/Accounts/{n}', 'ManagerAccount', 'v1_3_0', Id=str(n),
                   Name='User Account', UserName=a.username if a else '', Password=None,
                   RoleId=a.role if a else 'ReadOnly', Enabled=bool(a and a.enabled), Locked=False,
                   Links={'Role': ref(f'/redfish/v1/AccountService/Roles/{a.role if a else "ReadOnly"}')})

    def roles(self, sim, p):
        return coll(p, 'RoleCollection', 'Roles Collection',
                    [f'{p}/{r}' for r in ('Administrator', 'Operator', 'ReadOnly')])

    def role(self, sim, p, r):
        priv = {'Administrator': ['Login', 'ConfigureManager', 'ConfigureUsers', 'ConfigureSelf',
                                  'ConfigureComponents'],
                'Operator': ['Login', 'ConfigureSelf', 'ConfigureComponents'], 'ReadOnly': ['Login', 'ConfigureSelf']}
        if r not in priv:
            raise NonImplemente(p)
        return res(p, 'Role', 'v1_2_1', Id=r, Name=f'{r} User Role', RoleId=r, IsPredefined=True,
                   AssignedPrivileges=priv[r])

    # ---------------------------------------------------------------- services
    def taskservice(self, sim, p):
        return res(p, 'TaskService', 'v1_1_0', Id='TaskService', Name='Task Service', ServiceEnabled=True,
                   CompletedTaskOverWritePolicy='Oldest', Tasks=ref('/redfish/v1/TaskService/Tasks'),
                   DateTime=maintenant_iso(), Status=ok_status())

    def taches(self, sim, p):
        return coll(p, 'TaskCollection', 'Task Collection', [f'{p}/{j["Id"]}' for j in sim.jobs()])

    def tache(self, sim, p, jid):
        j = sim.job(jid)
        etat = {'Completed': 'Completed', 'Failed': 'Exception', 'Running': 'Running'}.get(j['JobState'], 'New')
        return res(p, 'Task', 'v1_4_0', Id=jid, Name=j['Name'], TaskState=etat, PercentComplete=j['PercentComplete'],
                   TaskStatus='OK' if etat != 'Exception' else 'Critical', StartTime=maintenant_iso(j['cree']),
                   Messages=[{'MessageId': 'Base.1.4.Success', 'Message': j['Message']}])

    def eventservice(self, sim, p):
        return res(p, 'EventService', 'v1_0_8', Id='EventService', Name='Event Service', ServiceEnabled=True,
                   DeliveryRetryAttempts=3, DeliveryRetryIntervalSeconds=30,
                   EventTypesForSubscription=['StatusChange', 'ResourceUpdated', 'ResourceAdded', 'ResourceRemoved',
                                              'Alert'], Subscriptions=ref('/redfish/v1/EventService/Subscriptions'),
                   Status=ok_status())

    def abonnements(self, sim, p):
        return coll(p, 'EventDestinationCollection', 'Event Subscriptions Collection', [])

    def updateservice(self, sim, p):
        return res(p, 'UpdateService', 'v1_2_0', Id='UpdateService', Name='Update Service', ServiceEnabled=True,
                   FirmwareInventory=ref('/redfish/v1/UpdateService/FirmwareInventory'), Status=ok_status())

    def composants(self, sim) -> list[tuple[str, str, str]]:
        """(identifiant, nom, version)."""
        return [('1', sim.persona.produit, sim.cfg.firmware), ('2', 'System Firmware', sim.cfg.bios_version)]

    def firmwares(self, sim, p):
        return coll(p, 'SoftwareInventoryCollection', 'Firmware Inventory Collection',
                    [f'{p}/{i}' for i, _, _ in self.composants(sim)])

    def firmware(self, sim, p, fid):
        c = next((x for x in self.composants(sim) if x[0].lower() == fid.lower()), None)
        if c is None:
            raise NonImplemente(p)
        return res(p, 'SoftwareInventory', 'v1_2_0', Id=c[0], Name=c[1], Version=c[2], Updateable=False,
                   Status=ok_status())

    def registres(self, sim, p):
        return coll(p, 'MessageRegistryFileCollection', 'Registry File Collection',
                    [f'{p}/{n}' for n in ('Base', self.registre_bios(sim))])

    def registre(self, sim, p, nom):
        if nom.lower() == self.registre_bios(sim).lower():
            return self.registre_bios_contenu(sim, p)
        if nom.lower() == 'base':
            return res(p, 'MessageRegistryFile', 'v1_1_0', Id='Base', Name='Base Message Registry File',
                       Registry='Base.1.15.0', Languages=['en'], Location=[{'Language': 'en',
                                                                            'PublicationUri':
                                                                            'https://redfish.dmtf.org/registries/'
                                                                            'Base.1.15.0.json'}])
        raise NonImplemente(p)

    def schemas_json(self, sim, p):
        return coll(p, 'JsonSchemaFileCollection', 'JSON Schema File Collection', [])

    # ---------------------------------------------------------------- écritures
    def poster(self, sim, p: str, corps: dict, agent: str):
        p = p.rstrip('/')
        pl = p.lower()
        if pl == f'{self.SYS}/Actions/ComputerSystem.Reset'.lower():
            t = corps.get('ResetType')
            if not t:
                raise ErreurBmc('The action ComputerSystem.Reset requires the parameter ResetType.',
                                'Base.1.4.ActionParameterMissing', 400, ['ComputerSystem.Reset', 'ResetType'])
            if t not in self.RESET_SYS:
                raise ErreurBmc(f'The value {t} for the parameter ResetType is not supported.',
                                'Base.1.4.ActionParameterValueNotInList', 400, [t, 'ResetType'])
            sim.reset({'ForceOn': 'On'}.get(t, t), agent)
            return 200, msg_succes(), {}
        for k, emp in self.medias(sim).items():
            ch = self.chemin_media(k).lower()
            if pl == f'{ch}/actions/virtualmedia.insertmedia':
                return self.inserer(sim, emp, corps, agent)
            if pl == f'{ch}/actions/virtualmedia.ejectmedia':
                return self.ejecter(sim, emp, agent)
        for base in (self.SYS, self.MGR):
            for nom in self.EFFACABLES:
                if pl == f'{base}/LogServices/{nom}/Actions/LogService.ClearLog'.lower():
                    k, t = self.type_journal(base, nom)
                    if k:
                        self.effacer(sim, t, agent)
                        return 200, msg_succes(), {}
        if pl == f'{self.MGR}/Actions/Manager.Reset'.lower():
            sim.lc('RAC0182', f'{sim.persona.nom} reset requested (simulated: the service stays available).',
                   agent=agent)
            return 200, msg_succes(), {}
        if pl == f'{self.SYS}/Bios/Actions/Bios.ResetBios'.lower():
            sim.etat['bios'] = {}
            sim.etat['bios_pending'] = {}
            sim.sauver()
            sim.lc('BIOS003', 'BIOS reset to default settings requested.', agent=agent)
            return 200, msg_succes(), {}
        raise NonImplemente(p)

    def effacer(self, sim, t, agent):
        if t == 'sel':
            sim.effacer_sel(agent)
        else:
            from . import store
            store.x("DELETE FROM journal WHERE bmc=? AND type='lc'", (sim.id,))
            sim.lc('LOG001', 'The event log was cleared.', agent=agent)

    def inserer(self, sim, emp, corps, agent):
        img = corps.get('Image')
        if not img:
            raise ErreurBmc('The action InsertMedia requires the parameter Image.', 'Base.1.4.ActionParameterMissing',
                            400, ['InsertMedia', 'Image'])
        if emp is None:
            raise sim.erreur('non_simule', 'this virtual media device has no drive on the linked VM')
        sim.inserer(emp, img, corps.get('UserName') or '', corps.get('Password') or '', '', agent)
        return 200, msg_succes(), {}

    def ejecter(self, sim, emp, agent):
        if emp is None:
            raise sim.erreur('media_absent')
        sim.ejecter(emp, agent)
        return 200, msg_succes(), {}

    def modifier(self, sim, p: str, corps: dict, agent: str):
        p = p.rstrip('/')
        pl = p.lower()
        if pl == self.SYS.lower():
            return self.modifier_systeme(sim, corps, agent)
        if pl == f'{self.SYS}/Bios/{self.BIOS_SETTINGS}'.lower():
            attrs = corps.get('Attributes')
            if not isinstance(attrs, dict) or not attrs:
                raise ErreurBmc('The request body is missing the Attributes property.', 'Base.1.4.PropertyMissing',
                                400, ['Attributes'])
            sim.regler_bios(attrs, agent)
            return 200, msg_succes(), {}
        m = re.fullmatch(r'/redfish/v1/accountservice/accounts/(\d+)', pl)
        if m:
            return self.modifier_compte(sim, int(m.group(1)), corps, agent)
        for k, emp in self.medias(sim).items():
            if pl == self.chemin_media(k).lower():
                return self.modifier_media(sim, emp, corps, agent)
        if pl in ('/redfish/v1/sessionservice', '/redfish/v1/accountservice'):
            return 200, msg_succes(), {}
        raise NonImplemente(p)

    def modifier_compte(self, sim, n, corps, agent):
        return modifier_compte(sim, n, corps, agent)

    def modifier_media(self, sim, emp, corps, agent):
        if emp is None:
            raise sim.erreur('non_simule', 'this virtual media device has no drive on the linked VM')
        if corps.get('Image') is None and corps.get('Inserted') is False or corps.get('Image') == '':
            sim.ejecter(emp, agent)
        elif corps.get('Image'):
            sim.inserer(emp, corps['Image'], corps.get('UserName') or '', corps.get('Password') or '', '', agent)
        return 200, msg_succes(), {}

    def modifier_systeme(self, sim, corps, agent):
        for k in corps:
            if k not in ('Boot', 'IndicatorLED', 'LocationIndicatorActive', 'AssetTag', 'HostName', self.OEM):
                raise ErreurBmc(f'The property {k} is a read only property and cannot be assigned a value.',
                                'Base.1.4.PropertyNotWritable', 400, [k])
        b = corps.get('Boot') or {}
        if any(k in b for k in ('BootSourceOverrideTarget', 'BootSourceOverrideEnabled', 'BootSourceOverrideMode')):
            t = b.get('BootSourceOverrideTarget')
            sim.regler_demarrage(self.cible_depuis(t) if t is not None else None, b.get('BootSourceOverrideEnabled'),
                                 b.get('BootSourceOverrideMode'), agent)
        if 'IndicatorLED' in corps or 'LocationIndicatorActive' in corps:
            on = corps.get('LocationIndicatorActive', corps.get('IndicatorLED') in ('Lit', 'Blinking'))
            sim.etat['identify'] = bool(on)
            sim.sauver()
        return 200, msg_succes(), {}

    def supprimer(self, sim, p: str, agent: str):
        raise NonImplemente(p)

    def metadata(self) -> str:
        from .redfish import metadata
        return metadata()

    def session_rf(self, sim, loc, sid):
        return self.apres(sim, self.session(sim, loc, sid))


def horodatage(t: float | None = None) -> str:
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(t))
