"""Flux réseau de l'appliance kbmc (source unique de la page Ports : interface d'administration, docs/ports.md,
docs/ports.en.md, docs/ports.html, docs/images/ports-*.svg ; générés par tools/docs/schema-ports.py).

Relevé dans le code : écoutes de kbmc/server.py (administration 443/TCP, BMC 443/TCP, 22/TCP, 623/UDP sur l'IP
dédiée de chaque BMC, ports réglables par BMC dans bmcs[].services), clients de kbmc/vsphere.py (API vSphere et
/folder du datastore 443/TCP, ticket WebMKS de l'hôte ESXi 443/TCP, port série réseau sol_port), kbmc/media.py
(HTTP/HTTPS, NFS par libnfs 2049 (+111 portmapper en NFSv3), SMB 445), kbmc/acces.py et kbmc/annuaire.py (Keycloak
443, LDAPS 636, StartTLS 389), kbmc/alertes.py (SMTP 587/465/25, syslog 514 UDP/TCP, 6514 TLS), kbmc/maj.py (GitHub,
GitLab, serveur HTTP), kbmc/appbackup.py (sauvegarde : SMB 445, NFS 2049 + 111 et mountd, SFTP 22), services système de l'OVA (DHCP, DNS, NTP) ; contrôlé par « ss -tulpn » sur l'appliance.
tests/test_ports.py vérifie les ports par défaut contre le modèle de configuration et appliance/nftables.conf.
Adresses : exemples RFC 5737 uniquement.
"""

OPT = False
DEV_NOTE = {'fr': 'poste de développement seulement (dev-serve.sh), jamais dans l\'OVA',
            'en': 'development workstation only (dev-serve.sh), never in the OVA'}
APPLIANCE = {'fr': 'Appliance kbmc', 'en': 'kbmc appliance'}
POSTE = {'fr': 'Poste d\'administration', 'en': 'Admin workstation'}
OUTILS = {'fr': 'Outils et opérateurs', 'en': 'Tools and operators'}
BMC = {'fr': 'IP dédiée de chaque BMC', 'en': 'Dedicated IP of each BMC'}
IMAGES = {'fr': 'Serveur d\'images', 'en': 'Image server'}
ESXI = {'fr': 'Hôte ESXi de la VM', 'en': 'ESXi host of the VM'}
DEVP = {'fr': 'Poste de développement', 'en': 'Development workstation'}
NAS = {'fr': 'Destination des sauvegardes (NAS)', 'en': 'Backup destination (NAS)'}

# Icône de kbmc (favicon de l'interface, ramenée au tracé 24×24) : carte de BMC avec voyant et deux lignes.
ICONE = 'M2.5 5.5h19v13h-19z M6.8 12h.01 M11 9.8h7.5 M11 14.2h5.2'

DONNEES = {
    'id': 'kbmc',
    'name': 'kbmc',
    'icon_app': ICONE,
    'intro': {
        'fr': "Flux de l'appliance kbmc, relevés dans le code et contrôlés par « ss -tulpn » sur l'appliance. Son "
              "pare-feu n'ouvre que l'administration et les ports d'écoute des BMC déclarées ; tout le reste entrant "
              "est refusé.",
        'en': 'Flows of the kbmc appliance, taken from the code and checked with “ss -tulpn” on the appliance. Its '
              'firewall only opens the administration and the listening ports of the declared BMCs; all other '
              'inbound traffic is dropped.',
    },
    'flows': [
        # entrants
        {'id': 'admin', 'src': POSTE, 'dst': {'fr': 'Appliance (IP d\'administration)', 'en': 'Appliance (admin IP)'},
         'port': '443', 'proto': 'TCP', 'required': True},
        {'id': 'bmc-https', 'src': OUTILS, 'dst': BMC, 'port': '443', 'proto': 'TCP', 'required': True,
         'note': {'fr': 'web, Redfish, console virtuelle, téléversement d\'image',
                  'en': 'web, Redfish, virtual console, image upload'}},
        {'id': 'bmc-ssh', 'src': OUTILS, 'dst': BMC, 'port': '22', 'proto': 'TCP', 'required': OPT,
         'note': {'fr': 'CLI SSH (racadm, SMASH CLP, CLI Lenovo), console série',
                  'en': 'SSH CLI (racadm, SMASH CLP, Lenovo CLI), serial console'}},
        {'id': 'bmc-ipmi', 'src': OUTILS, 'dst': BMC, 'port': '623', 'proto': 'UDP', 'required': OPT,
         'note': {'fr': 'IPMI sur le LAN (RMCP+), Serial over LAN', 'en': 'IPMI over LAN (RMCP+), Serial over LAN'}},
        {'id': 'ping', 'src': {'fr': 'Réseau d\'administration et des BMC', 'en': 'Administration and BMC networks'},
         'dst': {'fr': 'Appliance et IP des BMC', 'en': 'Appliance and BMC IPs'}, 'port': '—', 'proto': 'ICMP',
         'required': OPT},
        # sortants : hyperviseur et médias
        {'id': 'vcenter', 'src': APPLIANCE, 'dst': 'vCenter', 'port': '443', 'proto': 'TCP', 'required': True,
         'note': {'fr': 'API vSphere, dépôt des images sur le datastore (/folder)',
                  'en': 'vSphere API, image transfer to the datastore (/folder)'}},
        {'id': 'webmks', 'src': APPLIANCE, 'dst': ESXI, 'port': '443', 'proto': 'TCP', 'required': OPT,
         'note': {'fr': 'console de la VM (ticket WebMKS)', 'en': 'VM console (WebMKS ticket)'}},
        {'id': 'serie', 'src': APPLIANCE, 'dst': ESXI, 'port': 'sol_port', 'proto': 'TCP', 'required': OPT,
         'note': {'fr': 'port série réseau de la VM (SOL), déclaré par BMC (1024-65535)',
                  'en': 'VM network serial port (SOL), declared per BMC (1024-65535)'}},
        {'id': 'media-http', 'src': APPLIANCE, 'dst': IMAGES, 'port': '80, 443', 'proto': 'TCP', 'required': OPT},
        {'id': 'media-nfs', 'src': APPLIANCE, 'dst': IMAGES, 'port': '2049', 'proto': 'TCP', 'required': OPT},
        {'id': 'media-nfs-pm', 'src': APPLIANCE, 'dst': IMAGES, 'port': '111', 'proto': 'TCP', 'required': OPT,
         'note': {'fr': 'portmapper, export NFSv3', 'en': 'portmapper, NFSv3 export'}},
        {'id': 'media-smb', 'src': APPLIANCE, 'dst': IMAGES, 'port': '445', 'proto': 'TCP', 'required': OPT},
        # sortants : services de l'infrastructure
        {'id': 'dhcp', 'src': APPLIANCE, 'dst': {'fr': 'Serveur DHCP', 'en': 'DHCP server'}, 'port': '67 → 68',
         'proto': 'UDP', 'required': OPT,
         'note': {'fr': 'premier démarrage sans adresse fixe', 'en': 'first boot without a static address'}},
        {'id': 'dns', 'src': APPLIANCE, 'dst': {'fr': 'Serveurs DNS', 'en': 'DNS servers'}, 'port': '53',
         'proto': 'TCP+UDP', 'required': OPT},
        {'id': 'ntp', 'src': APPLIANCE, 'dst': {'fr': 'Serveurs NTP', 'en': 'NTP servers'}, 'port': '123',
         'proto': 'UDP', 'required': OPT},
        {'id': 'keycloak', 'src': APPLIANCE, 'dst': 'Keycloak (OIDC)', 'port': '443', 'proto': 'TCP', 'required': OPT},
        {'id': 'ldaps', 'src': APPLIANCE, 'dst': {'fr': 'Contrôleurs Active Directory', 'en': 'Active Directory controllers'},
         'port': '636', 'proto': 'TCP', 'required': OPT},
        {'id': 'ldap-starttls', 'src': APPLIANCE,
         'dst': {'fr': 'Contrôleurs Active Directory', 'en': 'Active Directory controllers'}, 'port': '389',
         'proto': 'TCP', 'required': OPT, 'note': {'fr': 'StartTLS', 'en': 'StartTLS'}},
        {'id': 'smtp', 'src': APPLIANCE, 'dst': {'fr': 'Serveur SMTP', 'en': 'SMTP server'}, 'port': '587, 465, 25',
         'proto': 'TCP', 'required': OPT, 'note': {'fr': 'alertes par e-mail', 'en': 'e-mail alerts'}},
        {'id': 'syslog', 'src': APPLIANCE, 'dst': {'fr': 'Serveur syslog', 'en': 'Syslog server'}, 'port': '514',
         'proto': 'TCP+UDP', 'required': OPT},
        {'id': 'syslog-tls', 'src': APPLIANCE, 'dst': {'fr': 'Serveur syslog', 'en': 'Syslog server'}, 'port': '6514',
         'proto': 'TCP', 'required': OPT, 'note': {'fr': 'syslog sur TLS', 'en': 'syslog over TLS'}},
        {'id': 'maj', 'src': APPLIANCE, 'dst': {'fr': 'Source des mises à jour (GitHub, GitLab, HTTP)',
                                               'en': 'Update source (GitHub, GitLab, HTTP)'},
         'port': '443', 'proto': 'TCP', 'required': OPT},
        {'id': 'maj-http', 'src': APPLIANCE, 'dst': {'fr': 'Source des mises à jour (GitHub, GitLab, HTTP)',
                                                    'en': 'Update source (GitHub, GitLab, HTTP)'},
         'port': '80', 'proto': 'TCP', 'required': OPT,
         'note': {'fr': 'serveur HTTP sans TLS (archive contrôlée par SHA256SUMS)',
                  'en': 'HTTP server without TLS (archive checked against SHA256SUMS)'}},
        # sortants : sauvegarde de l'application (.kbak) vers la destination réglée (kbmc/appbackup.py)
        {'id': 'kbak-smb', 'src': APPLIANCE, 'dst': NAS, 'port': '445', 'proto': 'TCP', 'required': OPT,
         'note': {'fr': 'sauvegarde de l\'application, SMB 2/3 (smbclient)',
                  'en': 'application backup, SMB 2/3 (smbclient)'}},
        {'id': 'kbak-nfs', 'src': APPLIANCE, 'dst': NAS, 'port': '2049', 'proto': 'TCP', 'required': OPT,
         'note': {'fr': 'sauvegarde de l\'application, NFS v3 (libnfs, sans montage)',
                  'en': 'application backup, NFS v3 (libnfs, no mount)'}},
        {'id': 'kbak-nfs-pm', 'src': APPLIANCE, 'dst': NAS, 'port': '111, mountd', 'proto': 'TCP', 'required': OPT,
         'note': {'fr': 'portmapper puis service mountd du serveur NFS (port fixé sur le serveur)',
                  'en': 'portmapper then the NFS server mountd service (port set on the server)'}},
        {'id': 'kbak-sftp', 'src': APPLIANCE, 'dst': NAS, 'port': '22', 'proto': 'TCP', 'required': OPT,
         'note': {'fr': 'sauvegarde de l\'application, SFTP (port réglable)',
                  'en': 'application backup, SFTP (port can be changed)'}},
        # poste de développement (tools/essais/dev-serve.sh, serveur-iso.py)
        {'id': 'dev-admin', 'src': OUTILS, 'dst': DEVP, 'port': '8445', 'proto': 'TCP', 'required': OPT,
         'note': DEV_NOTE},
        {'id': 'dev-https', 'src': OUTILS, 'dst': DEVP, 'port': '9000 + n', 'proto': 'TCP', 'required': OPT,
         'note': {'fr': 'HTTPS de la BMC n (KBMC_DEV_PORTS), développement seulement',
                  'en': 'HTTPS of BMC n (KBMC_DEV_PORTS), development only'}},
        {'id': 'dev-ssh', 'src': OUTILS, 'dst': DEVP, 'port': '9100 + n', 'proto': 'TCP', 'required': OPT,
         'note': {'fr': 'SSH de la BMC n, développement seulement', 'en': 'SSH of BMC n, development only'}},
        {'id': 'dev-ipmi', 'src': OUTILS, 'dst': DEVP, 'port': '9200 + n', 'proto': 'UDP', 'required': OPT,
         'note': {'fr': 'IPMI de la BMC n, développement seulement', 'en': 'IPMI of BMC n, development only'}},
        {'id': 'dev-iso', 'src': DEVP, 'dst': {'fr': 'Serveur d\'images des essais', 'en': 'Test image server'},
         'port': '8780', 'proto': 'TCP', 'required': OPT,
         'note': {'fr': 'tools/essais/serveur-iso.py, développement seulement',
                  'en': 'tools/essais/serveur-iso.py, development only'}},
    ],
    'notes': [
        {'fr': 'Ports des BMC réglables par BMC (bmcs[].services) : le pare-feu de l\'appliance suit sans redémarrage.',
         'en': 'BMC ports can be changed per BMC (bmcs[].services): the appliance firewall follows without a restart.'},
        {'fr': 'SOL : la règle « remoteSerialPort » du pare-feu de l\'hôte ESXi doit être active.',
         'en': 'SOL: the “remoteSerialPort” rule of the ESXi host firewall must be enabled.'},
    ],
}

# Nœuds communs aux schémas (col/row posés par déploiement)
def _n(id_, col, row, rows, icon, label, sub=None):
    n = {'id': id_, 'col': col, 'row': row, 'rows': rows, 'icon': icon, 'label': label}
    if sub:
        n['sub'] = sub
    return n


L_POSTE = POSTE
L_OUTILS = OUTILS
S_OUTILS = [{'fr': 'navigateur, Redfish, ipmitool,', 'en': 'browser, Redfish, ipmitool,'}, 'Ansible']
L_ADM = {'fr': 'Administration', 'en': 'Administration'}
L_BMCS = {'fr': 'BMC simulées', 'en': 'Simulated BMCs'}
S_BMC1 = {'fr': 'une IP dédiée chacune', 'en': 'one dedicated IP each'}
L_MOTEUR = {'fr': 'Service kbmc', 'en': 'kbmc service'}
S_MOTEUR = [{'fr': 'client vSphere,', 'en': 'vSphere client,'}, {'fr': 'cache de médias', 'en': 'media cache'}]
L_ESXI = {'fr': 'Hôte ESXi', 'en': 'ESXi host'}
S_ESXI = [{'fr': 'VM liées', 'en': 'linked VMs'}]
S_MEDIA = ['HTTP(S), NFS, SMB']


def _coeur(m):
    """Liens de m (service kbmc ou pare-feu) vers l'hyperviseur et le serveur d'images."""
    return [
        {'from': m, 'to': 'vc', 'port': '443', 'proto': 'tcp', 'flow': 'vcenter'},
        {'from': m, 'to': 'esxi', 'port': '443', 'proto': 'tcp', 'flow': 'webmks'},
        {'from': m, 'to': 'esxi', 'port': 'sol_port', 'proto': 'tcp', 'flow': 'serie'},
        {'from': m, 'to': 'media', 'port': '80, 443', 'proto': 'tcp', 'flow': 'media-http'},
        {'from': m, 'to': 'media', 'port': '2049, 111', 'proto': 'tcp', 'flow': 'media-nfs'},
        {'from': m, 'to': 'media', 'port': '2049, 111', 'proto': 'tcp', 'flow': 'media-nfs-pm'},   # même flèche
        {'from': m, 'to': 'media', 'port': '445', 'proto': 'tcp', 'flow': 'media-smb'},
    ]


def _droite(col, r):
    """vCenter, hôte ESXi et serveur d'images, en colonne col à partir de la rangée r."""
    return [_n('vc', col, r, 2, 'vmware', 'vCenter'),
            _n('esxi', col, r + 2, 2, 'vmware', L_ESXI, S_ESXI),
            _n('media', col, r + 4, 2, 'stockage', IMAGES, S_MEDIA)]


def _entrants(src_poste, src_outils, adm, bmcs):
    return [
        {'from': src_poste, 'to': adm, 'port': '443', 'proto': 'tcp', 'flow': 'admin'},
        {'from': src_outils, 'to': bmcs, 'port': '443', 'proto': 'tcp', 'flow': 'bmc-https'},
        {'from': src_outils, 'to': bmcs, 'port': '22', 'proto': 'tcp', 'flow': 'bmc-ssh'},
        {'from': src_outils, 'to': bmcs, 'port': '623', 'proto': 'udp', 'flow': 'bmc-ipmi'},
        {'from': src_outils, 'to': bmcs, 'proto': 'autre', 'autre': 'ICMP', 'flow': 'ping'},
    ]


DONNEES['deployments'] = [
    {'id': 'alias', 'title': {'fr': 'BMC en alias IP', 'en': 'BMCs as IP aliases'},
     'desc': {'fr': 'Appliance seule : les IP des BMC sont des alias sur la carte d\'administration.',
              'en': 'Appliance alone: the BMC IPs are aliases on the administration NIC.'},
     'nodes': [
         _n('poste', 0, 0, 2, 'navigateur', L_POSTE),
         _n('outils', 0, 2, 3, 'poste', L_OUTILS, S_OUTILS),
         _n('adm', 1, 0, 2, 'self', L_ADM, [{'fr': 'carte 1', 'en': 'NIC 1'}]),
         _n('bmcs', 1, 2, 3, 'bmc', L_BMCS, [S_BMC1, {'fr': 'alias IP (carte 1)', 'en': 'IP aliases (NIC 1)'}]),
         _n('moteur', 1, 5, 6, 'self', L_MOTEUR, S_MOTEUR),
         *_droite(2, 5),
     ],
     'zones': [{'label': APPLIANCE, 'nodes': ['adm', 'bmcs', 'moteur']}],
     'links': _entrants('poste', 'outils', 'adm', 'bmcs') + _coeur('moteur')},
    {'id': 'vlan', 'title': {'fr': 'VLAN dédié aux BMC', 'en': 'Dedicated BMC VLAN'},
     'desc': {'fr': 'BMC sur un VLAN hors bande : seconde carte ou sous-interface 802.1Q (network.oob).',
              'en': 'BMCs on an out-of-band VLAN: second NIC or 802.1Q sub-interface (network.oob).'},
     'nodes': [
         _n('poste', 0, 0, 2, 'navigateur', L_POSTE),
         _n('outils', 0, 3, 3, 'poste', L_OUTILS, S_OUTILS),
         _n('adm', 1, 0, 2, 'self', L_ADM, [{'fr': 'carte 1', 'en': 'NIC 1'}]),
         _n('bmcs', 1, 3, 3, 'bmc', L_BMCS, [S_BMC1, {'fr': 'carte 2 ou VLAN', 'en': 'NIC 2 or VLAN'}]),
         _n('moteur', 1, 6, 6, 'self', L_MOTEUR, S_MOTEUR),
         *_droite(2, 6),
     ],
     'zones': [{'label': {'fr': 'Réseau d\'administration', 'en': 'Administration network'}, 'nodes': ['poste']},
               {'label': {'fr': 'VLAN des BMC', 'en': 'BMC VLAN'}, 'nodes': ['outils']},
               {'label': APPLIANCE, 'nodes': ['adm', 'bmcs', 'moteur']}],
     'links': _entrants('poste', 'outils', 'adm', 'bmcs') + _coeur('moteur')},
    {'id': 'pare-feu', 'title': {'fr': 'Avec pare-feu', 'en': 'With firewalls'},
     'desc': {'fr': 'Pare-feu entre la zone des outils, l\'appliance et la zone des hyperviseurs : flux à autoriser.',
              'en': 'Firewalls between the tools zone, the appliance and the hypervisor zone: flows to allow.'},
     'nodes': [
         _n('poste', 0, 0, 2, 'navigateur', L_POSTE),
         _n('outils', 0, 3, 3, 'poste', L_OUTILS, S_OUTILS),
         _n('pf1', 1, 0, 6, 'parefeu', {'fr': 'Pare-feu', 'en': 'Firewall'}),
         _n('adm', 2, 0, 2, 'self', L_ADM),
         _n('bmcs', 2, 3, 3, 'bmc', L_BMCS, [S_BMC1]),
         _n('moteur', 2, 7, 6, 'self', L_MOTEUR, S_MOTEUR),
         _n('pf2', 1, 7, 6, 'parefeu', {'fr': 'Pare-feu', 'en': 'Firewall'}),
         *_droite(0, 7),
     ],
     'zones': [{'label': {'fr': 'Zone des outils', 'en': 'Tools zone'}, 'nodes': ['poste', 'outils']},
               {'label': APPLIANCE, 'nodes': ['adm', 'bmcs', 'moteur']},
               {'label': {'fr': 'Zone des hyperviseurs', 'en': 'Hypervisor zone'}, 'nodes': ['vc', 'esxi', 'media']}],
     'links': _entrants('poste', 'outils', 'pf1', 'pf1') + _entrants('pf1', 'pf1', 'adm', 'bmcs')
              + [dict(li, to='pf2') for li in _coeur('moteur')] + _coeur('pf2')},
    {'id': 'services', 'title': {'fr': 'Services réseau', 'en': 'Network services'},
     'desc': {'fr': 'Flux sortants facultatifs, selon les réglages (Système, Accès & sécurité, Alertes, Journaux, '
                    'Mises à jour, Sauvegarde de l\'application).',
              'en': 'Optional outbound flows, depending on the settings (System, Access & security, Alerts, Logs, '
                    'Updates, Application backup).'},
     'nodes': [
         _n('dhcp', 0, 0, 2, 'reseau', {'fr': 'Serveur DHCP', 'en': 'DHCP server'}),
         _n('dns', 0, 2, 2, 'dns', {'fr': 'Serveurs DNS', 'en': 'DNS servers'}),
         _n('ntp', 0, 4, 2, 'horloge', {'fr': 'Serveurs NTP', 'en': 'NTP servers'}),
         _n('kc', 0, 6, 2, 'keycloak', 'Keycloak', ['OIDC']),
         _n('ad', 0, 8, 2, 'annuaire', 'Active Directory', ['LDAPS']),
         _n('app', 1, 0, 10, 'self', APPLIANCE),
         _n('smtp', 2, 0, 2, 'mail', {'fr': 'Serveur SMTP', 'en': 'SMTP server'}, [{'fr': 'alertes', 'en': 'alerts'}]),
         _n('syslog', 2, 2, 3, 'journal', {'fr': 'Serveur syslog', 'en': 'Syslog server'}, ['RFC 5424']),
         _n('maj', 2, 5, 2, 'github', {'fr': 'Mises à jour', 'en': 'Updates'},
            [{'fr': 'GitHub, GitLab,', 'en': 'GitHub, GitLab,'}, {'fr': 'serveur HTTP', 'en': 'HTTP server'}]),
         _n('nas', 2, 7, 3, 'stockage', NAS, [{'fr': 'sauvegarde .kbak', 'en': '.kbak backup'}, 'SMB, NFS, SFTP']),
     ],
     'links': [
         {'from': 'app', 'to': 'dhcp', 'port': '67 → 68', 'proto': 'udp', 'flow': 'dhcp'},
         {'from': 'app', 'to': 'dns', 'port': '53', 'proto': 'tcp+udp', 'flow': 'dns'},
         {'from': 'app', 'to': 'ntp', 'port': '123', 'proto': 'udp', 'flow': 'ntp'},
         {'from': 'app', 'to': 'kc', 'port': '443', 'proto': 'tcp', 'flow': 'keycloak'},
         {'from': 'app', 'to': 'ad', 'port': '636', 'proto': 'tcp', 'flow': 'ldaps'},
         {'from': 'app', 'to': 'ad', 'port': '389', 'proto': 'tcp', 'flow': 'ldap-starttls'},
         {'from': 'app', 'to': 'smtp', 'port': '587, 465, 25', 'proto': 'tcp', 'flow': 'smtp'},
         {'from': 'app', 'to': 'syslog', 'port': '514', 'proto': 'tcp+udp', 'flow': 'syslog'},
         {'from': 'app', 'to': 'syslog', 'port': '6514', 'proto': 'tcp', 'flow': 'syslog-tls'},
         {'from': 'app', 'to': 'maj', 'port': '443', 'proto': 'tcp', 'flow': 'maj'},
         {'from': 'app', 'to': 'maj', 'port': '80', 'proto': 'tcp', 'flow': 'maj-http'},
         {'from': 'app', 'to': 'nas', 'port': '445', 'proto': 'tcp', 'flow': 'kbak-smb'},
         {'from': 'app', 'to': 'nas', 'port': '2049', 'proto': 'tcp', 'flow': 'kbak-nfs'},
         {'from': 'app', 'to': 'nas', 'port': '111, mountd', 'proto': 'tcp', 'flow': 'kbak-nfs-pm'},
         {'from': 'app', 'to': 'nas', 'port': '22', 'proto': 'tcp', 'flow': 'kbak-sftp'},
     ]},
    {'id': 'dev', 'title': {'fr': 'Poste de développement', 'en': 'Development workstation'},
     'desc': {'fr': 'tools/essais/dev-serve.sh, sans alias IP : jamais dans l\'OVA.',
              'en': 'tools/essais/dev-serve.sh, without IP aliases: never in the OVA.'},
     'nodes': [
         _n('outils', 0, 0, 3, 'poste', L_OUTILS, S_OUTILS),
         _n('dev', 1, 0, 3, 'self', {'fr': 'kbmc (dev-serve.sh)', 'en': 'kbmc (dev-serve.sh)'},
            [{'fr': 'BMC n : ports 9000/9100/9200 + n', 'en': 'BMC n: ports 9000/9100/9200 + n'}]),
         _n('iso', 2, 0, 3, 'stockage', {'fr': 'Serveur d\'images', 'en': 'Image server'}, ['serveur-iso.py']),
     ],
     'links': [
         {'from': 'outils', 'to': 'dev', 'port': '8445', 'proto': 'tcp', 'flow': 'dev-admin'},
         {'from': 'outils', 'to': 'dev', 'port': '9000 + n', 'proto': 'tcp', 'flow': 'dev-https'},
         {'from': 'outils', 'to': 'dev', 'port': '9100 + n', 'proto': 'tcp', 'flow': 'dev-ssh'},
         {'from': 'outils', 'to': 'dev', 'port': '9200 + n', 'proto': 'udp', 'flow': 'dev-ipmi'},
         {'from': 'dev', 'to': 'iso', 'port': '8780', 'proto': 'tcp', 'flow': 'dev-iso'},
     ]},
]
