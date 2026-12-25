"""Service Redfish des BMC simulées de la famille Lenovo (XClarity Controller, XClarity Controller 2, IMM2).

Arbre DMTF commun (kbmc.rf_base) et extensions « Oem.Lenovo » décrites par la documentation publique de l'API
Redfish de Lenovo : attributs UEFI « Groupe_Réglage » en attente sous Bios/Pending, média virtuel EXT1 à EXT4
(montage distant, action InsertMedia) et RDOC1 / RDOC2 (images téléversées), journaux d'événements et d'audit,
action BootToBIOSSetup. IMM2 n'expose qu'un Redfish de base (système, châssis, manager, comptes, sessions) : son
média distant se monte par l'interface web ou la commande `rdmount` de sa CLI.
"""
from __future__ import annotations

from .engine import ErreurBmc, maintenant_iso
from .personas import lenovo as L
from .rf_base import Arbre, NonImplemente, erreur_json, msg_succes, ok_status, ref

IMM2_ROUTES = ('/redfish/v1', '/redfish/v1/odata', '/redfish/v1/systems', '/redfish/v1/systems/1',
               '/redfish/v1/managers', '/redfish/v1/managers/1', '/redfish/v1/chassis', '/redfish/v1/chassis/1',
               '/redfish/v1/chassis/1/thermal', '/redfish/v1/chassis/1/power', '/redfish/v1/sessionservice',
               '/redfish/v1/sessionservice/sessions', '/redfish/v1/accountservice',
               '/redfish/v1/accountservice/accounts', '/redfish/v1/accountservice/roles',
               '/redfish/v1/managers/1/ethernetinterfaces', '/redfish/v1/managers/1/networkprotocol',
               '/redfish/v1/updateservice', '/redfish/v1/updateservice/firmwareinventory')
IMM2_PREFIXES = ('/redfish/v1/sessionservice/sessions/', '/redfish/v1/accountservice/accounts/',
                 '/redfish/v1/accountservice/roles/', '/redfish/v1/managers/1/ethernetinterfaces/',
                 '/redfish/v1/updateservice/firmwareinventory/')


class ArbreLenovo(Arbre):
    BIOS_SETTINGS = 'Pending'
    CTRL = 'RAID_Slot1'
    JOURNAUX_SYS = {'ActiveLog': 'sel', 'PlatformLog': 'sel'}
    JOURNAUX_MGR = {'AuditLog': 'lc', 'EventLog': 'lc'}
    EFFACABLES = ('PlatformLog', 'AuditLog', 'EventLog')
    RESET_SYS = ('On', 'Nmi', 'GracefulShutdown', 'GracefulRestart', 'ForceOn', 'ForceOff', 'ForceRestart')
    CIBLES = ('None', 'Pxe', 'Cd', 'Usb', 'Hdd', 'BiosSetup', 'UefiTarget')
    TEMPS = [('Ambient Temp', 23), ('CPU1 Temp', 42), ('CPU2 Temp', 41), ('PCH Temp', 46), ('Exhaust Temp', 35)]
    FANS = [f'Fan {i} Tach' for i in range(1, 7)]

    def construire(self):
        super().construire()
        self.r(f'{self.MGR}/Oem/Lenovo/FoD', self.fod)
        self.r(f'{self.MGR}/Oem/Lenovo/FoD/Keys', self.fod_cles)
        self.r(f'{self.MGR}/NetworkProtocol/Oem/Lenovo/DNS', self.dns)

        self.r(f'{self.MGR}/Oem/Lenovo/FoD/Keys/1', self.fod_cle)

    @staticmethod
    def imm2_lisible(p: str) -> bool:
        pl = (p.split('#')[0].rstrip('/') or '/redfish/v1').lower()
        return pl in IMM2_ROUTES or pl.startswith(IMM2_PREFIXES)

    def lire(self, sim, p):
        if sim.persona.id == 'imm2' and not self.imm2_lisible(p):
            raise NonImplemente(p)
        return super().lire(sim, p)

    def apres(self, sim, d):
        """IMM2 : les liens vers des ressources absentes de son Redfish réduit ne sont pas rendus."""
        if sim.persona.id != 'imm2':
            return d

        def elaguer(x):
            if isinstance(x, dict):
                return {k: elaguer(v) for k, v in x.items()
                        if not (isinstance(v, dict) and set(v) == {'@odata.id'} and not self.imm2_lisible(v['@odata.id']))}
            if isinstance(x, list):
                return [elaguer(v) for v in x if not (isinstance(v, dict) and set(v) == {'@odata.id'}
                                                      and not self.imm2_lisible(v['@odata.id']))]
            return x
        return elaguer(d)

    # ---------------------------------------------------------------- identifiants Lenovo
    def medias(self, sim):
        if sim.persona.id == 'imm2':
            return {}
        return {'EXT1': '1', 'EXT2': None, 'EXT3': None, 'EXT4': None, 'RDOC1': None, 'RDOC2': None}

    def types_media(self, k):
        return ['CD', 'DVD', 'USBStick'] if k.startswith('EXT') else ['CD', 'DVD']

    def sku(self, sim):
        return L.mtm(sim)

    def version_bios(self, sim):
        return L.version_uefi(sim)

    def registre_bios(self, sim):
        return 'BiosAttributeRegistry.1.0.0'

    def nom_socket(self, n):
        return f'CPU {n + 1}'

    def ids_dimm(self, sim):
        from .personas import dell
        d = dell.dimms(sim.materiel()['memoire_mo'])
        return [(str(i + 1), mo, f'DIMM {i + 1}') for i, mo in enumerate(d)]

    def nom_journal(self, k):
        return {'ActiveLog': 'Active Events', 'PlatformLog': 'Platform Event Log', 'AuditLog': 'Audit Log',
                'EventLog': 'Event Log'}[k]

    def msgid_journal(self, e):
        return f'FQXSP{e["msgid"][:6].upper()}{"I" if e["severite"] == "Informational" else "W"}'

    def noms_boot(self):
        return {'Boot0000': 'Hard Disk 0', 'Boot0001': 'Virtual CD/DVD', 'Boot0002': 'Network 1 PXE IPv4'}

    def composants(self, sim):
        x = sim.persona.id != 'imm2'
        nom = 'XCC' if x else 'IMM2'
        c = [('BMC-Primary', f'{nom} Primary Firmware', L.version_bmc(sim)),
             ('BMC-Backup', f'{nom} Backup Firmware', L.version_bmc(sim)),
             ('UEFI', 'UEFI', L.version_uefi(sim))]
        if x:
            c += [('LXPM', 'LXPM', f'{L.build(sim, "uefi_build")[:4]}LXPM-3.10'),
                  ('LXPMWindowsDriver', 'LXPM Windows Driver', '1.32'), ('LXPMLinuxDriver', 'LXPM Linux Driver',
                                                                         '1.31')]
        return c

    # ---------------------------------------------------------------- ressources
    def racine(self, sim, p):
        r = super().racine(sim, p)
        r['Product'] = sim.persona.produit
        r['Oem'] = {'Lenovo': {'@odata.type': '#LenovoServiceRoot.v1_0_0.LenovoServiceRoot',
                               'FirmwareVersion': L.version_bmc(sim), 'MachineType': L.modele(sim)['mtm'],
                               'SerialNumber': sim.cfg.service_tag}}
        return r

    def systeme(self, sim, p):
        r = super().systeme(sim, p)
        on = self.on(sim)
        r['Name'] = sim.cfg.model.removeprefix('ThinkSystem ') if sim.persona.id != 'imm2' else sim.cfg.model
        r['Model'] = f'{L.mtm(sim)}'
        r['Oem'] = {'Lenovo': {'@odata.type': '#LenovoComputerSystem.v1_0_0.LenovoComputerSystem',
                               'SystemStatus': 'OSBooted' if on else 'SystemOff', 'TotalPowerOnHours': 1,
                               'NumberOfReboots': 1, 'FrontPanelUSB': {'PortSwitchingTo': 'Server', 'IDButton': 'On'},
                               'ProductName': sim.cfg.model}}
        r['Actions']['Oem'] = {'#LenovoComputerSystem.BootToBIOSSetup': {
            'target': f'{self.SYS}/Actions/Oem/LenovoComputerSystem.BootToBIOSSetup'}}
        if sim.persona.id == 'imm2':
            for k in ('Bios', 'Storage', 'SecureBoot', 'LogServices', 'Processors', 'Memory', 'EthernetInterfaces'):
                r.pop(k, None)
        return r

    def manager(self, sim, p):
        r = super().manager(sim, p)
        r['Model'] = sim.persona.produit
        r['FirmwareVersion'] = L.version_bmc(sim)
        r['Oem'] = {'Lenovo': {'@odata.type': '#LenovoManager.v1_0_0.LenovoManager', 'release_name': sim.persona.nom,
                               'FoD': ref(f'{self.MGR}/Oem/Lenovo/FoD')}}
        if sim.persona.id == 'imm2':
            r.pop('VirtualMedia', None)
            r.pop('LogServices', None)
        return r

    def fod(self, sim, p):
        return {'@odata.id': p, '@odata.type': '#LenovoFoDService.v1_0_0.LenovoFoDService', 'Id': 'FoD',
                'Name': 'Features on Demand', 'Keys': ref(f'{p}/Keys')}

    def fod_cle(self, sim, p):
        if sim.cfg.license == 'standard':
            raise NonImplemente(p)
        n = sim.persona.licences[sim.cfg.license]
        return {'@odata.id': p, '@odata.type': '#LenovoFoDKey.v1_0_0.LenovoFoDKey', 'Id': '1', 'Name': 'FoD Key',
                'Description': f'{sim.persona.nom} {n} Upgrade', 'Status': ok_status(), 'Expires': 'NO CONSTRAINTS',
                'UseCount': 'NO CONSTRAINTS', 'Type': 'Feature Key'}

    def fod_cles(self, sim, p):
        m = [self.fod_cle(sim, f'{p}/1')] if sim.cfg.license != 'standard' else []
        return {'@odata.id': p, '@odata.type': '#LenovoFoDKeyCollection.LenovoFoDKeyCollection',
                'Name': 'FoD Key Collection', 'Members': m, 'Members@odata.count': len(m)}

    def dns(self, sim, p):
        return {'@odata.id': p, '@odata.type': '#LenovoDNS.v1_0_0.LenovoDNS', 'Id': 'DNS', 'Name': 'DNS',
                'DNSEnable': True, 'IPv4Address1': sim.cfg.network.gateway or '0.0.0.0', 'IPv4Address2': '0.0.0.0',
                'DDNS': [{'DDNSEnable': True, 'DomainName': '', 'DomainNameSource': 'DHCP'}]}

    def slots_visibles(self, sim):
        lo, hi = sim.persona.slots
        return list(range(lo, hi + 1))           # XCC : les 12 comptes existent, vides s'ils ne sont pas utilisés

    def compte(self, sim, p, n):
        r = super().compte(sim, p, n)
        r['Oem'] = {'Lenovo': {'@odata.type': '#LenovoManagerAccount.v1_0_0.LenovoManagerAccount',
                               'SSHPublicKey': [], 'PasswordExpirationPeriodDays': 0}}
        return r

    # ---------------------------------------------------------------- écritures OEM
    def poster(self, sim, p, corps, agent):
        pl = p.rstrip('/').lower()
        if pl == f'{self.SYS}/Actions/Oem/LenovoComputerSystem.BootToBIOSSetup'.lower():
            sim.regler_demarrage('BiosSetup', 'Once', agent=agent)
            sim.reset('ForceRestart' if self.on(sim) else 'On', agent)
            return 200, msg_succes(), {}
        if sim.persona.id == 'imm2' and 'virtualmedia' in pl:
            raise NonImplemente(p)
        return super().poster(sim, p, corps, agent)

    def modifier_systeme(self, sim, corps, agent):
        return super().modifier_systeme(sim, corps, agent)


ARBRE = ArbreLenovo()
lire, poster, modifier, supprimer = ARBRE.lire, ARBRE.poster, ARBRE.modifier, ARBRE.supprimer
metadata, session_rf = ARBRE.metadata, ARBRE.session_rf
__all__ = ['lire', 'poster', 'modifier', 'supprimer', 'metadata', 'session_rf', 'NonImplemente', 'erreur_json',
           'maintenant_iso', 'ErreurBmc']
