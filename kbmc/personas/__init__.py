"""Personnalités de BMC simulées par kbmc : une entrée par solution (famille, modèles, licences, formats de
firmware et de numéro de série, identifiants IPMI, modules Redfish / CLI / interface web).

Données fonctionnelles seulement (noms de produits, de modèles et de licences, formats publics) ; aucun texte, logo
ou fichier des éditeurs. Les noms de produits décrivent une compatibilité : kbmc n'est affilié à aucun éditeur.

Familles :
  dell   — iDRAC 8 / 9 / 10 : Redfish Dell (kbmc.redfish), racadm en SSH, interface « dell » ;
  hpe    — iLO 5 / 6 / 7    : Redfish HPE (kbmc.rf_hpe), CLI SMASH CLP « </>hpiLO-> », interface « ilo » ;
  lenovo — XCC / XCC2 / IMM2 : Redfish Lenovo (kbmc.rf_lenovo), CLI « system> », interfaces « xcc » et « imm2 ».
"""
from __future__ import annotations

import importlib
import secrets
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Persona:
    id: str                       # identifiant de configuration (solution)
    famille: str                  # dell | hpe | lenovo
    nom: str                      # nom court affiché (« iDRAC 9 »)
    produit: str                  # nom long (« Integrated Dell Remote Access Controller 9 »)
    editeur: str                  # « Dell », « HPE », « Lenovo »
    fabricant: str                # Manufacturer Redfish du système
    ui: str                       # dossier de l'interface web (kbmc/static/<ui>)
    cli: str                      # racadm | smash | lenovo
    rf: str                       # module Redfish
    modeles: dict                 # modèle → caractéristiques (processeur, génération, hauteur…)
    licences: dict                # identifiant → nom affiché
    licence_defaut: str
    licences_media: tuple         # licences donnant le média virtuel et la console
    fw_motif: str                 # format du firmware de la BMC (expression régulière)
    fw_defaut: str
    bios_defaut: str
    serie_long: int               # numéro de série : longueur (Service Tag Dell : 7)
    serie_prefixe: str = ''
    compte: tuple = ('root', 'calvin')     # compte d'usine proposé par l'assistant (banc de test)
    slots: tuple = (2, 16)        # emplacements de comptes
    user_max: int = 16            # longueur maximale d'un nom de compte
    iana: int = 674               # numéro d'entreprise IANA (IPMI Get Device ID)
    produit_ipmi: int = 0x0100
    suffixe: str = '-bmc'         # suffixe proposé pour le nom DNS
    rv: str = '1.17.0'            # RedfishVersion
    variante: dict = field(default_factory=dict)

    @property
    def module_rf(self):
        return importlib.import_module(f'kbmc.{self.rf}')

    def serie(self) -> str:
        alpha = '0123456789BCDFGHJKLMNPQRSTVWXYZ'
        n = self.serie_long - len(self.serie_prefixe)
        return self.serie_prefixe + ''.join(secrets.choice(alpha) for _ in range(n))


_CPU_IC = 'Intel(R) Xeon(R) Gold 6338 CPU @ 2.00GHz'
_CPU_SR = 'Intel(R) Xeon(R) Gold 6430'
_CPU_GR = 'Intel(R) Xeon(R) 6740P'
_CPU_BW = 'Intel(R) Xeon(R) CPU E5-2650 v4 @ 2.20GHz'
_CPU_SK = 'Intel(R) Xeon(R) Gold 6230 CPU @ 2.10GHz'

DELL_LIC = {'basic': 'Basic', 'express': 'Express', 'enterprise': 'Enterprise', 'datacenter': 'Datacenter'}

PERSONAS: dict[str, Persona] = {}


def _p(**kw):
    p = Persona(**kw)
    PERSONAS[p.id] = p


_p(id='idrac8', famille='dell', nom='iDRAC 8', produit='Integrated Dell Remote Access Controller 8', editeur='Dell',
   fabricant='Dell Inc.', ui='dell', cli='racadm', rf='redfish', rv='1.6.0', suffixe='-idrac',
   modeles={'PowerEdge R630': {'gen': 13, 'u': 1, 'cpu': _CPU_BW, 'cpu_vitesse': 2200, 'perc': 'PERC H730 Mini',
                               'nic': 'Broadcom Gigabit Ethernet BCM5720', 'dimm_vitesse': 2400, 'cpld': '1.0.2'},
            'PowerEdge R730': {'gen': 13, 'u': 2, 'cpu': _CPU_BW, 'cpu_vitesse': 2200, 'perc': 'PERC H730P Mini',
                               'nic': 'Broadcom Gigabit Ethernet BCM5720', 'dimm_vitesse': 2400, 'cpld': '1.0.6'}},
   licences={k: DELL_LIC[k] for k in ('basic', 'express', 'enterprise')}, licence_defaut='enterprise',
   licences_media=('enterprise',), fw_motif=r'^2\.[0-9]{2}\.[0-9]{2}\.[0-9]{2}$', fw_defaut='2.86.86.86',
   bios_defaut='2.19.0', serie_long=7, produit_ipmi=0x0100,
   variante={'gen_mgr': '13G Monolithic', 'lic_prefixe': 'iDRAC8', 'media_systeme': False, 'titre': 'iDRAC8'})
_p(id='idrac9', famille='dell', nom='iDRAC 9', produit='Integrated Dell Remote Access Controller 9', editeur='Dell',
   fabricant='Dell Inc.', ui='dell', cli='racadm', rf='redfish', rv='1.17.0', suffixe='-idrac',
   modeles={'PowerEdge R650': {'gen': 15, 'u': 1, 'cpu': _CPU_IC, 'cpu_vitesse': 2000, 'perc': 'PERC H755 Front',
                               'nic': 'Broadcom Gigabit Ethernet BCM5720', 'dimm_vitesse': 3200, 'cpld': '1.0.6'},
            'PowerEdge R750': {'gen': 15, 'u': 2, 'cpu': _CPU_IC, 'cpu_vitesse': 2000, 'perc': 'PERC H755 Front',
                               'nic': 'Broadcom Gigabit Ethernet BCM5720', 'dimm_vitesse': 3200, 'cpld': '1.0.6'},
            'PowerEdge R760': {'gen': 16, 'u': 2, 'cpu': _CPU_SR, 'cpu_vitesse': 2100, 'perc': 'PERC H965i Front',
                               'nic': 'Broadcom Gigabit Ethernet BCM5720', 'dimm_vitesse': 4800, 'cpld': '1.1.1'}},
   licences=dict(DELL_LIC), licence_defaut='enterprise', licences_media=('enterprise', 'datacenter'),
   fw_motif=r'^[4-7]\.[0-9]{2}\.[0-9]{2}\.[0-9]{2}$', fw_defaut='7.10.70.00', bios_defaut='1.14.1', serie_long=7,
   produit_ipmi=0x0100, variante={'lic_prefixe': 'iDRAC9', 'titre': 'iDRAC9'})
_p(id='idrac10', famille='dell', nom='iDRAC 10', produit='Integrated Dell Remote Access Controller 10',
   editeur='Dell', fabricant='Dell Inc.', ui='dell', cli='racadm', rf='redfish', rv='1.20.1', suffixe='-idrac',
   modeles={'PowerEdge R670': {'gen': 17, 'u': 1, 'cpu': _CPU_GR, 'cpu_vitesse': 2100, 'perc': 'PERC H975i Front',
                               'nic': 'Broadcom Gigabit Ethernet BCM5720', 'dimm_vitesse': 6400, 'cpld': '1.0.3'},
            'PowerEdge R770': {'gen': 17, 'u': 2, 'cpu': _CPU_GR, 'cpu_vitesse': 2100, 'perc': 'PERC H975i Front',
                               'nic': 'Broadcom Gigabit Ethernet BCM5720', 'dimm_vitesse': 6400, 'cpld': '1.0.3'}},
   licences={'basic': 'Core', 'enterprise': 'Enterprise', 'datacenter': 'Datacenter'}, licence_defaut='enterprise',
   licences_media=('enterprise', 'datacenter'), fw_motif=r'^1\.[0-9]{2}\.[0-9]{2}\.[0-9]{2}$',
   fw_defaut='1.20.80.50', bios_defaut='1.4.4', serie_long=7, produit_ipmi=0x0100,
   variante={'lic_prefixe': 'iDRAC10', 'media_systeme': True, 'titre': 'iDRAC10'})

HPE_LIC = {'standard': 'iLO Standard', 'advanced': 'iLO Advanced',
           'advanced-premium': 'iLO Advanced Premium Security Edition'}
_HPE = dict(famille='hpe', editeur='HPE', fabricant='HPE', ui='ilo', cli='smash', rf='rf_hpe',
            licence_defaut='advanced', licences_media=('advanced', 'advanced-premium'), serie_long=10,
            serie_prefixe='CZJ', compte=('Administrator', 'kbmc-ilo-admin'), slots=(1, 12), user_max=39, iana=47196,
            suffixe='-ilo')
_p(id='ilo5', nom='iLO 5', produit='Integrated Lights-Out 5', rv='1.6.0', fw_motif=r'^[12]\.[0-9]{2}$|^3\.[0-9]{2}$',
   fw_defaut='3.01', bios_defaut='U30 v2.90', licences=dict(HPE_LIC), produit_ipmi=0x2000,
   modeles={'ProLiant DL360 Gen10': {'gen': 10, 'u': 1, 'cpu': _CPU_SK, 'cpu_vitesse': 2100, 'rom': 'U32',
                                     'nic': 'HPE Ethernet 1Gb 4-port 331i Adapter', 'dimm_vitesse': 2933,
                                     'sa': 'HPE Smart Array P408i-a SR Gen10', 'produit': '867959-B21'},
            'ProLiant DL380 Gen10': {'gen': 10, 'u': 2, 'cpu': _CPU_SK, 'cpu_vitesse': 2100, 'rom': 'U30',
                                     'nic': 'HPE Ethernet 1Gb 4-port 331i Adapter', 'dimm_vitesse': 2933,
                                     'sa': 'HPE Smart Array P408i-a SR Gen10', 'produit': '868703-B21'},
            'ProLiant DL380 Gen10 Plus': {'gen': 10, 'u': 2, 'cpu': _CPU_IC, 'cpu_vitesse': 2000, 'rom': 'U46',
                                          'nic': 'Intel(R) Ethernet 1Gb 4-port 366FLR Adapter',
                                          'dimm_vitesse': 3200, 'sa': 'HPE Smart Array P408i-a SR Gen10',
                                          'produit': 'P05172-B21'}},
   variante={'slash': True, 'titre': 'iLO 5'}, **_HPE)
_p(id='ilo6', nom='iLO 6', produit='Integrated Lights-Out 6', rv='1.20.1', fw_motif=r'^1\.[0-9]{2}$',
   fw_defaut='1.79', bios_defaut='U54 v2.50', licences=dict(HPE_LIC), produit_ipmi=0x3000,
   modeles={'ProLiant DL360 Gen11': {'gen': 11, 'u': 1, 'cpu': _CPU_SR, 'cpu_vitesse': 2100, 'rom': 'U63',
                                     'nic': 'Broadcom BCM5719 Ethernet 1Gb 4-port Base-T OCP3 Adapter',
                                     'dimm_vitesse': 4800, 'sa': 'HPE MR408i-o Gen11', 'produit': 'P52499-B21'},
            'ProLiant DL380 Gen11': {'gen': 11, 'u': 2, 'cpu': _CPU_SR, 'cpu_vitesse': 2100, 'rom': 'U54',
                                     'nic': 'Broadcom BCM5719 Ethernet 1Gb 4-port Base-T OCP3 Adapter',
                                     'dimm_vitesse': 4800, 'sa': 'HPE MR408i-o Gen11', 'produit': 'P52534-B21'}},
   variante={'slash': False, 'titre': 'iLO 6'}, **_HPE)
_p(id='ilo7', nom='iLO 7', produit='Integrated Lights-Out 7', rv='1.21.0', fw_motif=r'^1\.[0-9]{2}\.[0-9]{2}$',
   fw_defaut='1.21.00', bios_defaut='U68 v1.20', licences=dict(HPE_LIC), produit_ipmi=0x4000,
   modeles={'ProLiant DL360 Gen12': {'gen': 12, 'u': 1, 'cpu': _CPU_GR, 'cpu_vitesse': 2100, 'rom': 'U68',
                                     'nic': 'Broadcom BCM5719 Ethernet 1Gb 4-port Base-T OCP3 Adapter',
                                     'dimm_vitesse': 6400, 'sa': 'HPE MR408i-o Gen11', 'produit': 'P71673-B21'},
            'ProLiant DL380 Gen12': {'gen': 12, 'u': 2, 'cpu': _CPU_GR, 'cpu_vitesse': 2100, 'rom': 'U69',
                                     'nic': 'Broadcom BCM5719 Ethernet 1Gb 4-port Base-T OCP3 Adapter',
                                     'dimm_vitesse': 6400, 'sa': 'HPE MR408i-o Gen11', 'produit': 'P71677-B21'}},
   variante={'slash': False, 'titre': 'iLO 7'}, **_HPE)

LEN_LIC = {'standard': 'Standard', 'advanced': 'Advanced', 'enterprise': 'Enterprise'}
_LEN = dict(famille='lenovo', editeur='Lenovo', fabricant='Lenovo', cli='lenovo', rf='rf_lenovo',
            licence_defaut='enterprise', licences_media=('advanced', 'enterprise'), serie_long=8,
            compte=('USERID', 'PASSW0RD'), slots=(1, 12), user_max=16, iana=19046)
_p(id='xcc', nom='XCC', produit='Lenovo XClarity Controller', ui='xcc', rv='1.15.0', fw_motif=r'^[0-9]\.[0-9]{2}$',
   fw_defaut='9.60', bios_defaut='4.20', licences=dict(LEN_LIC), produit_ipmi=0x0201, suffixe='-xcc',
   modeles={'ThinkSystem SR630': {'gen': 1, 'u': 1, 'cpu': _CPU_SK, 'cpu_vitesse': 2100, 'mtm': '7X02',
                                  'nic': 'Intel X722 LOM', 'dimm_vitesse': 2933, 'raid': 'ThinkSystem RAID 930-8i'},
            'ThinkSystem SR650': {'gen': 1, 'u': 2, 'cpu': _CPU_SK, 'cpu_vitesse': 2100, 'mtm': '7X06',
                                  'nic': 'Intel X722 LOM', 'dimm_vitesse': 2933, 'raid': 'ThinkSystem RAID 930-8i'},
            'ThinkSystem SR650 V2': {'gen': 2, 'u': 2, 'cpu': _CPU_IC, 'cpu_vitesse': 2000, 'mtm': '7Z73',
                                     'nic': 'Broadcom 5719 OCP', 'dimm_vitesse': 3200,
                                     'raid': 'ThinkSystem RAID 940-8i'}},
   variante={'titre': 'XClarity Controller', 'build': 'TGBT', 'uefi_build': 'TEE1'}, **_LEN)
_p(id='xcc2', nom='XCC2', produit='Lenovo XClarity Controller 2', ui='xcc', rv='1.17.0',
   fw_motif=r'^[0-9]\.[0-9]{2}$', fw_defaut='5.30', bios_defaut='3.30', licences=dict(LEN_LIC, platinum='Platinum'),
   produit_ipmi=0x0202, suffixe='-xcc',
   modeles={'ThinkSystem SR630 V3': {'gen': 3, 'u': 1, 'cpu': _CPU_SR, 'cpu_vitesse': 2100, 'mtm': '7D72',
                                     'nic': 'Broadcom 5719 OCP', 'dimm_vitesse': 4800,
                                     'raid': 'ThinkSystem RAID 940-16i'},
            'ThinkSystem SR650 V3': {'gen': 3, 'u': 2, 'cpu': _CPU_SR, 'cpu_vitesse': 2100, 'mtm': '7D76',
                                     'nic': 'Broadcom 5719 OCP', 'dimm_vitesse': 4800,
                                     'raid': 'ThinkSystem RAID 940-16i'}},
   variante={'titre': 'XClarity Controller 2', 'build': 'ESX3', 'uefi_build': 'ESE1', 'xcc2': True},
   **{**_LEN, 'licences_media': ('advanced', 'enterprise', 'platinum')})
_p(id='imm2', nom='IMM2', produit='Integrated Management Module II', ui='imm2', rv='1.0.2',
   fw_motif=r'^[1-4]\.[0-9]{2}$', fw_defaut='4.90', bios_defaut='2.50', produit_ipmi=0x0122, suffixe='-imm',
   licences={'standard': 'IMM Standard', 'advanced': 'IMM Advanced Upgrade (FoD)'},
   modeles={'System x3550 M5': {'gen': 5, 'u': 1, 'cpu': _CPU_BW, 'cpu_vitesse': 2200, 'mtm': '8869',
                                'nic': 'Intel I350 Gigabit', 'dimm_vitesse': 2400, 'raid': 'ServeRAID M5210'},
            'System x3650 M5': {'gen': 5, 'u': 2, 'cpu': _CPU_BW, 'cpu_vitesse': 2200, 'mtm': '8871',
                                'nic': 'Intel I350 Gigabit', 'dimm_vitesse': 2400, 'raid': 'ServeRAID M5210'}},
   variante={'titre': 'Integrated Management Module II', 'build': 'TCOO', 'uefi_build': 'TCE1'},
   **{**_LEN, 'licence_defaut': 'advanced', 'licences_media': ('advanced',), 'serie_long': 7})

SOLUTIONS = tuple(PERSONAS)
TOUTES_LICENCES = tuple(sorted({k for p in PERSONAS.values() for k in p.licences}))


def get(solution: str) -> Persona:
    return PERSONAS[solution]
