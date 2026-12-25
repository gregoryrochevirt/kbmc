"""Service Redfish des BMC simulées de la famille HPE (iLO 5, iLO 6, iLO 7).

Arbre DMTF commun (kbmc.rf_base) et extensions « Oem.Hpe » décrites par la documentation publique de l'API Redfish
d'iLO : service racine (Manager, Moniker, Sessions), PostState et actions PowerButton / SystemReset du système,
média virtuel (BootOnNextServerReset, InsertVirtualMedia / EjectVirtualMedia), service de licence, journaux IML et
IEL. iLO 5 rend ses URI avec une barre oblique finale ; iLO 6 et 7 sans. Les chemins sont insensibles à la casse.
"""
from __future__ import annotations

from .engine import ErreurBmc, maintenant_iso
from .personas import hpe as H
from .rf_base import Arbre, NonImplemente, erreur_json, msg_succes, ok_status, ref



class ArbreHpe(Arbre):
    BIOS_SETTINGS = 'Settings'
    CTRL = 'DE00A000'
    JOURNAUX_SYS = {'IML': 'sel'}
    JOURNAUX_MGR = {'IEL': 'lc'}
    EFFACABLES = ('IML', 'IEL')
    CIBLES = ('None', 'Cd', 'Hdd', 'Usb', 'Utilities', 'BiosSetup', 'Pxe', 'UefiTarget')
    TEMPS = [('01-Inlet Ambient', 22), ('02-CPU 1', 40), ('03-CPU 2', 40), ('04-P1 DIMM 1-6', 31),
             ('12-HD Max', 35), ('14-Chipset 1 Zone', 41), ('21-Exhaust Zone', 33)]
    FANS = [f'Fan {i}' for i in range(1, 7)]

    def construire(self):
        super().construire()
        M = self.MGR
        self.r(f'{M}/LicenseService', self.licences)
        self.r(f'{M}/LicenseService/1', self.licence)
        self.r(f'{M}/DateTime', self.date_heure)
        self.r(f'{M}/SecurityService', self.securite)
        self.r(f'{self.SYS}/BaseNetworkAdapters', self.cartes_hpe)
        self.r(f'{self.SYS}/BaseNetworkAdapters/1', self.carte_hpe)
        for b in self.CHEMINS_BOOT:
            self.r(f'{self.SYS}/{b}', self.boot_hpe)
            self.r(f'{self.SYS}/{b}/settings', self.boot_hpe)

    # Ordre de démarrage HPE (HpeServerBootSettings) : iLO 5 sous Bios/boot, iLO 6 et 7 sous Bios/oem/hpe/boot
    CHEMINS_BOOT = ('bios/boot', 'Bios/oem/hpe/boot')
    SOURCES_HPE = (('HD.EmbRAID.1.1', 'Embedded RAID 1 : HPE Smart Array - Logical Drive 1', 'Hdd'),
                    ('CD.Virtual.2.1', 'iLO Virtual USB 2 : iLO Virtual CD-ROM', 'Cd'),
                    ('NIC.LOM.1.1.IPv4', 'Embedded LOM 1 Port 1 : HPE Ethernet 1Gb 4-port - NIC (PXE IPv4)', 'Pxe'))

    def chemin_boot(self, sim):
        return f'{self.SYS}/{self.CHEMINS_BOOT[0 if sim.persona.variante.get("slash") else 1]}'

    def ordre_boot_hpe(self, sim):
        b = sim.etat['boot']
        tete = b['target'] if b['enabled'] == 'Continuous' and b['target'] in ('Cd', 'Pxe', 'Hdd') else 'Hdd'
        return sorted(self.SOURCES_HPE, key=lambda s: s[2] != tete)

    def cartes_hpe(self, sim, p):
        return {'@odata.id': p, '@odata.type': '#HpeBaseNetworkAdapterCollection.HpeBaseNetworkAdapterCollection',
                'Name': 'Base Network Adapter Collection', 'Members': [ref(f'{p}/1')], 'Members@odata.count': 1}

    def carte_hpe(self, sim, p):
        macs = [c['mac'] for c in sim.materiel().get('cartes', [])] or ['00:00:00:00:00:00']
        return {'@odata.id': p, '@odata.type': '#HpeBaseNetworkAdapter.v2_0_0.HpeBaseNetworkAdapter', 'Id': '1',
                'Name': 'HPE Ethernet 1Gb 4-port 331i Adapter - NIC', 'StructuredName': 'NIC.LOM.1.1',
                'Location': 'Embedded', 'PartNumber': '816551-001', 'Status': ok_status(),
                'PhysicalPorts': [{'MacAddress': m.upper(), 'Status': ok_status()} for m in macs]}

    def bios(self, sim, p):
        d = super().bios(sim, p)
        d['Oem'] = {'Hpe': {'@odata.type': '#HpeBiosExt.v2_0_0.HpeBiosExt',
                            'Links': {'Boot': ref(self.chemin_boot(sim))}}}
        return d

    def boot_hpe(self, sim, p):
        base = self.chemin_boot(sim)
        reglage = p.rstrip('/').lower().endswith('/settings')
        sources = [{'BootOptionNumber': f'000{i}', 'BootString': n, 'CorrelatableID': f'PciRoot(0x0)/Pci(0x{i + 1:X},0x0)',
                    'StructuredBootString': s, 'UEFIDevicePath': f'PciRoot(0x0)/Pci(0x{i + 1:X},0x0)'}
                   for i, (s, n, _) in enumerate(self.SOURCES_HPE)]
        d = {'@odata.id': base + ('/settings' if reglage else ''),
             '@odata.type': '#HpeServerBootSettings.v2_0_0.HpeServerBootSettings',
             'Id': 'settings' if reglage else 'boot',
             'Name': 'Boot Order Pending Settings' if reglage else 'Boot Order Current Settings',
             'BootSources': sources, 'DefaultBootOrder': ['Floppy', 'Cd', 'Usb', 'EmbeddedStorage', 'PcieSlotStorage',
                                                         'EmbeddedFlexLOM', 'PcieSlotNic', 'UefiShell'],
             'DesiredBootDevices': [], 'PersistentBootConfigOrder': [s[0] for s in self.ordre_boot_hpe(sim)]}
        if not reglage:
            d['@Redfish.Settings'] = {'@odata.type': '#Settings.v1_0_0.Settings',
                                      'SettingsObject': ref(base + '/settings')}
        return d

    def apres(self, sim, d):
        if not sim.persona.variante.get('slash'):
            return d
        return _slash(d)

    # ---------------------------------------------------------------- identifiants HPE
    def medias(self, sim):
        return {'1': '2', '2': '1'}     # 1 = Floppy / USBStick (pas de lecteur sur la VM), 2 = CD/DVD

    def types_media(self, k):
        return ['Floppy', 'USBStick'] if k == '1' else ['CD', 'DVD']

    def sku(self, sim):
        return H.modele(sim)['produit']

    def version_bios(self, sim):
        return H.rom(sim)

    def produit(self, sim):
        return sim.cfg.model

    def registre_bios(self, sim):
        rom = sim.cfg.bios_version.split()[0]
        return f'BiosAttributeRegistry{rom}.v1_2_0'

    def ids_dimm(self, sim):
        from .personas import dell
        d = dell.dimms(sim.materiel()['memoire_mo'])
        return [(f'proc{i % 2 + 1}dimm{i // 2 + 1}', mo, f'PROC {i % 2 + 1} DIMM {i // 2 + 1}')
                for i, mo in enumerate(d)]

    def nom_journal(self, k):
        return {'IML': 'Integrated Management Log', 'IEL': 'iLO Event Log'}[k]

    def noms_boot(self):
        return {f'Boot000{i}': n for i, (_, n, _) in enumerate(self.SOURCES_HPE)}

    def composants(self, sim):
        p = sim.persona
        rom = sim.cfg.bios_version.split()
        return [('1', p.produit, f'{sim.cfg.firmware} {"Jan 29 2024" if p.id == "ilo5" else "Nov 14 2025"}'),
                ('2', 'System ROM', H.rom(sim)), ('3', 'Redundant System ROM', H.rom(sim)),
                ('4', 'Intelligent Platform Abstraction Data', '14.6.0 Build 21'),
                ('5', 'System Programmable Logic Device', '0x31'), ('6', 'Power Management Controller Firmware',
                                                                    '1.0.9'),
                ('7', 'Server Platform Services (SPS) Firmware', '04.04.04.701'),
                ('8', 'Intelligent Provisioning', f'3.{60 + p.modeles[sim.cfg.model]["gen"]}.{len(rom)}'),
                ('9', H.modele(sim)['sa'], '7.21')]

    # ---------------------------------------------------------------- ressources
    def racine(self, sim, p):
        r = super().racine(sim, p)
        pe = sim.persona
        r['Name'] = 'HPE RESTful Root Service'
        r['Oem'] = {'Hpe': {
            '@odata.type': '#HpeiLOServiceExt.v2_4_0.HpeiLOServiceExt',
            'Manager': [{'DefaultLanguage': 'en', 'FQDN': sim.cfg.network.hostname,
                         'HostName': sim.cfg.network.hostname, 'IPManager': {'ManagerType': 'iLO'},
                         'Languages': [{'Language': 'en', 'TranslationName': 'English', 'Version': sim.cfg.firmware}],
                         'ManagerFirmwareVersion': sim.cfg.firmware, 'ManagerType': pe.nom,
                         'Status': {'Health': 'OK'}}],
            'Moniker': {'BMC': 'iLO', 'CLASS': 'Baseboard Management Controller', 'IPROV': 'Intelligent Provisioning',
                        'PRODABR': 'iLO', 'PRODFAM': 'Integrated Lights-Out', 'PRODGEN': pe.nom, 'PRODNAM': pe.produit,
                        'PRODTAG': f'HPE {pe.nom}', 'STDLIC': 'iLO Standard', 'ADVLIC': 'iLO Advanced',
                        'SYSFAM': 'ProLiant', 'VENDABR': 'HPE', 'VENDNAM': 'Hewlett Packard Enterprise'},
            'Sessions': {'CertCommonName': sim.cfg.network.hostname, 'CertificateLoginEnabled': False,
                         'KerberosEnabled': False, 'LDAPAuthLicenced': True, 'LDAPEnabled': False,
                         'LocalLoginEnabled': True, 'LoginFailureDelay': 0,
                         'LoginHint': {'Hint': 'POST to /Sessions to log in using the following JSON object:',
                                       'HintPOSTData': {'Password': 'password', 'UserName': 'username'}},
                         'SecurityOverride': False, 'ServerName': ''},
            'System': [{'Status': {'Health': 'OK'}}], 'Time': maintenant_iso()}}
        return r

    def systeme(self, sim, p):
        r = super().systeme(sim, p)
        on = self.on(sim)
        allow = list(self.RESET_SYS) + (['GracefulRestart'] if sim.persona.id != 'ilo5' else [])
        r['Actions']['#ComputerSystem.Reset']['ResetType@Redfish.AllowableValues'] = allow
        b = sim.etat['boot']
        r['Oem'] = {'Hpe': {
            '@odata.type': '#HpeComputerSystemExt.v2_10_0.HpeComputerSystemExt',
            'PostState': ('InPost' if sim.en_post() else 'FinishedPost') if on else 'PowerOff', 'PowerAutoOn': 'Restore',
            'PowerOnDelay': 'Minimum', 'PowerRegulatorMode': 'Dynamic', 'ServerSignature': H.cle_licence(sim)[-5:],
            'VirtualProfile': 'Inactive', 'CurrentPowerOnTimeSeconds': 0,
            'Bios': {'Current': {'VersionString': H.rom(sim)}, 'Backup': {'VersionString': H.rom(sim)}},
            'Actions': {'#HpeComputerSystemExt.PowerButton': {
                'PushType@Redfish.AllowableValues': ['Press', 'PressAndHold'],
                'target': f'{self.SYS}/Actions/Oem/Hpe/HpeComputerSystemExt.PowerButton'},
                '#HpeComputerSystemExt.SystemReset': {
                    'ResetType@Redfish.AllowableValues': ['ColdBoot', 'AuxCycle'],
                    'target': f'{self.SYS}/Actions/Oem/Hpe/HpeComputerSystemExt.SystemReset'}},
            'Links': {'NetworkAdapters': ref(f'{self.SYS}/BaseNetworkAdapters')}}}
        r['Boot']['BootSourceOverrideTarget'] = 'Cd' if b['target'] == 'Cd' else r['Boot']['BootSourceOverrideTarget']
        return r

    def manager(self, sim, p):
        r = super().manager(sim, p)
        pe = sim.persona
        maj, _, mineur = sim.cfg.firmware.partition('.')
        r['Model'] = pe.nom
        r['FirmwareVersion'] = f'{pe.nom} v{sim.cfg.firmware}'
        r['Oem'] = {'Hpe': {
            '@odata.type': '#HpeiLO.v2_9_0.HpeiLO',
            'Firmware': {'Current': {'Date': 'Jan 29 2024' if pe.id == 'ilo5' else 'Nov 14 2025', 'DebugBuild': False,
                                     'MajorVersion': int(maj), 'MinorVersion': int(mineur.split('.')[0]),
                                     'VersionString': f'{pe.nom} v{sim.cfg.firmware}'}},
            'License': {'LicenseKey': H.cle_licence(sim), 'LicenseString': pe.licences[sim.cfg.license],
                        'LicenseType': 'Perpetual'},
            'FederationConfig': {'IPv6MulticastScope': 'Site', 'MulticastAnnouncementInterval': 600,
                                 'MulticastDiscovery': 'Enabled', 'MulticastTimeToLive': 5, 'iLOFederationManagement':
                                 'Enabled'},
            'RequiredLoginForiLORBSU': False, 'IdleConnectionTimeoutMinutes': 30,
            'Links': {'LicenseService': ref(f'{self.MGR}/LicenseService'),
                      'DateTimeService': ref(f'{self.MGR}/DateTime'),
                      'SecurityService': ref(f'{self.MGR}/SecurityService')},
            'Actions': {'#HpeiLO.ClearRestApiState': {'target': f'{self.MGR}/Actions/Oem/Hpe/HpeiLO.ClearRestApiState'},
                        '#HpeiLO.ResetToFactoryDefaults': {
                            'ResetType@Redfish.AllowableValues': ['Default'],
                            'target': f'{self.MGR}/Actions/Oem/Hpe/HpeiLO.ResetToFactoryDefaults'}}}}
        return r

    def media_rf(self, sim, p, k, emp):
        r = super().media_rf(sim, p, k, emp)
        if emp is None:
            r['Actions'] = {}
        b = sim.etat['boot']
        r['Oem'] = {'Hpe': {
            '@odata.type': '#HpeiLOVirtualMedia.v2_2_0.HpeiLOVirtualMedia',
            'BootOnNextServerReset': bool(emp == '1' and b['target'] == 'Cd' and b['enabled'] == 'Once'),
            'Actions': {'#HpeiLOVirtualMedia.EjectVirtualMedia': {
                'target': f'{p}/Actions/Oem/Hpe/HpeiLOVirtualMedia.EjectVirtualMedia'},
                '#HpeiLOVirtualMedia.InsertVirtualMedia': {
                    'target': f'{p}/Actions/Oem/Hpe/HpeiLOVirtualMedia.InsertVirtualMedia'}}}}
        return r

    def compte(self, sim, p, n):
        r = super().compte(sim, p, n)
        r['Oem'] = {'Hpe': {'@odata.type': '#HpeiLOAccount.v2_2_0.HpeiLOAccount', 'LoginName': r['UserName'],
                            'Privileges': H.privileges(r['RoleId']), 'ServiceAccount': False}}
        return r

    def licences(self, sim, p):
        return {'@odata.id': p, '@odata.type': '#HpeiLOLicenseCollection.HpeiLOLicenseCollection',
                'Name': 'License Service', 'Members': [ref(f'{p}/1')], 'Members@odata.count': 1}

    def licence(self, sim, p):
        pe = sim.persona
        return {'@odata.id': p, '@odata.type': '#HpeiLOLicense.v2_3_0.HpeiLOLicense', 'Id': '1',
                'Name': 'iLO License', 'License': pe.licences[sim.cfg.license], 'LicenseKey': H.cle_licence(sim),
                'LicenseType': 'Perpetual', 'LicenseClass': 'FQL', 'Confirmation': {'ConfirmedStatus': True}}

    def date_heure(self, sim, p):
        return {'@odata.id': p, '@odata.type': '#HpeiLODateTime.v2_0_0.HpeiLODateTime', 'Id': 'DateTime',
                'Name': 'iLO Date and Time Settings', 'DateTime': maintenant_iso(), 'TimeZone': {'Name': 'Europe/Paris'},
                'NTPServers': [], 'StaticNTPServers': []}

    def securite(self, sim, p):
        return {'@odata.id': p, '@odata.type': '#HpeSecurityService.v2_3_1.HpeSecurityService', 'Id': 'SecurityService',
                'Name': 'iLO Security Service', 'SecurityState': 'Production', 'Status': ok_status()}

    # ---------------------------------------------------------------- écritures OEM
    def poster(self, sim, p, corps, agent):
        pl = p.rstrip('/').lower()
        if pl == f'{self.SYS}/Actions/Oem/Hpe/HpeComputerSystemExt.PowerButton'.lower():
            t = corps.get('PushType')
            if t not in ('Press', 'PressAndHold'):
                raise ErreurBmc(f'The value {t} for the parameter PushType is not supported.',
                                'Base.1.4.ActionParameterValueNotInList', 400, [str(t), 'PushType'])
            sim.reset('PushPowerButton' if t == 'Press' else 'ForceOff', agent)
            return 200, msg_succes(), {}
        if pl == f'{self.SYS}/Actions/Oem/Hpe/HpeComputerSystemExt.SystemReset'.lower():
            sim.reset('PowerCycle', agent)
            return 200, msg_succes(), {}
        for k, emp in self.medias(sim).items():
            ch = self.chemin_media(k).lower()
            if pl == f'{ch}/actions/oem/hpe/hpeilovirtualmedia.insertvirtualmedia':
                return self.inserer(sim, emp, corps, agent)
            if pl == f'{ch}/actions/oem/hpe/hpeilovirtualmedia.ejectvirtualmedia':
                return self.ejecter(sim, emp, agent)
        if pl == '/redfish/v1/accountservice/accounts':
            return self.creer_compte(sim, corps, agent)
        if pl == f'{self.MGR}/LicenseService'.lower():
            raise sim.erreur('non_simule', 'the license level is chosen in the kbmc appliance')
        if pl in (f'{self.MGR}/Actions/Oem/Hpe/HpeiLO.ClearRestApiState'.lower(),):
            return 200, msg_succes(), {}
        return super().poster(sim, p, corps, agent)

    def creer_compte(self, sim, corps, agent):
        lo, hi = sim.persona.slots
        pris = {a.slot for a in sim.cfg.accounts}
        libre = next((n for n in range(lo, hi + 1) if n not in pris), None)
        if libre is None:
            raise sim.erreur('non_simule', 'no free account slot')
        oem = (corps.get('Oem') or {}).get('Hpe') or {}
        c = {k: corps[k] for k in ('UserName', 'Password', 'RoleId', 'Enabled') if k in corps}
        c.setdefault('RoleId', H.role_depuis_privileges(oem.get('Privileges') or {}, 'ReadOnly'))
        st, corps_rep, _ = self.modifier_compte(sim, libre, c, agent)
        return 201, self.apres(sim, self.compte(sim, f'/redfish/v1/AccountService/Accounts/{libre}', libre)), \
            {'Location': f'/redfish/v1/AccountService/Accounts/{libre}'}

    def modifier_compte(self, sim, n, corps, agent):
        corps = dict(corps)
        oem = (corps.pop('Oem', None) or {}).get('Hpe') or {}
        if oem.get('Privileges') and 'RoleId' not in corps:
            corps['RoleId'] = H.role_depuis_privileges(oem['Privileges'], 'ReadOnly')
        if oem.get('LoginName') and 'UserName' not in corps:
            corps['UserName'] = oem['LoginName']
        return super().modifier_compte(sim, n, corps, agent)

    def modifier_media(self, sim, emp, corps, agent):
        oem = (corps.get('Oem') or {}).get('Hpe') or {}
        reste = {k: v for k, v in corps.items() if k != 'Oem'}
        if reste:
            super().modifier_media(sim, emp, reste, agent)
        if 'BootOnNextServerReset' in oem:
            if oem['BootOnNextServerReset']:
                sim.regler_demarrage('Cd', 'Once', agent=agent)
            elif sim.etat['boot']['target'] == 'Cd':
                sim.regler_demarrage('None', 'Disabled', agent=agent)
        return 200, msg_succes(), {}

    def modifier(self, sim, p, corps, agent):
        if p.rstrip('/').lower() in {f'{self.SYS}/{b}/settings'.lower() for b in self.CHEMINS_BOOT}:
            ordre = corps.get('PersistentBootConfigOrder')
            if not isinstance(ordre, list) or not ordre:
                raise ErreurBmc('The property PersistentBootConfigOrder is required.',
                                'Base.1.4.PropertyMissing', 400, ['PersistentBootConfigOrder'])
            tete = next((c for s, _, c in self.SOURCES_HPE if s == ordre[0]), None)
            if tete is None:
                raise ErreurBmc(f'The value {ordre[0]} for the property PersistentBootConfigOrder is not valid.',
                                'Base.1.4.PropertyValueNotInList', 400, [str(ordre[0]), 'PersistentBootConfigOrder'])
            sim.regler_demarrage(tete, 'Continuous', agent=agent)
            return 200, msg_succes(), {}
        return super().modifier(sim, p, corps, agent)

    def supprimer(self, sim, p, agent):
        import re
        m = re.fullmatch(r'/redfish/v1/accountservice/accounts/(\d+)', p.rstrip('/').lower())
        if m:
            self.modifier_compte(sim, int(m.group(1)), {'UserName': ''}, agent)
            return 200
        raise NonImplemente(p)


def _slash(d):
    """iLO 5 : URI rendues avec une barre oblique finale (« /redfish/v1/Systems/1/ »)."""
    if isinstance(d, dict):
        out = {}
        for k, v in d.items():
            if k in ('@odata.id', 'target', 'SettingsObject') and isinstance(v, str) and '#' not in v \
                    and not v.endswith('/'):
                v = v + '/'
            out[k] = _slash(v)
        return out
    if isinstance(d, list):
        return [_slash(x) for x in d]
    return d


ARBRE = ArbreHpe()
lire, poster, modifier, supprimer = ARBRE.lire, ARBRE.poster, ARBRE.modifier, ARBRE.supprimer
metadata, session_rf = ARBRE.metadata, ARBRE.session_rf
__all__ = ['lire', 'poster', 'modifier', 'supprimer', 'metadata', 'session_rf', 'NonImplemente', 'erreur_json']
