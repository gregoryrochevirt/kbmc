"""Flux réseau de l'appliance kbmc : tableau des ports (source unique de la page « Ports » de l'interface
d'administration, de docs/ports.md et de docs/ports.html), schémas par mode de déploiement et règles de pare-feu.

Chaque flux a été relevé dans le code (écoutes de kbmc/server.py, clients de kbmc/vsphere.py et kbmc/media.py,
services système de l'OVA) et contrôlé par `ss -tulpn` sur l'appliance ; tests/test_ports.py vérifie que les ports
par défaut du modèle de configuration et du pare-feu de l'OVA (appliance/nftables.conf) sont ceux de ce tableau.
"""
from __future__ import annotations

import re
from html import escape

from . import schemas
from .schemas import Plan, _svg

# (id, source, destination, port, protocole, sens, service, obligatoire, chiffré, défaut / réglage) — textes FR, EN
FLUX = [
    {'id': 'admin', 'src': ('Poste d\'administration', 'Administration workstation'),
     'dst': ('Appliance — IP d\'administration', 'Appliance — administration IP'), 'port': '443', 'proto': 'TCP',
     'sens': 'in', 'svc': ('Interface et API d\'administration (HTTPS)', 'Administration interface and API (HTTPS)'),
     'oblig': True, 'chiffre': ('TLS', 'TLS'),
     'regle': ('443 ; variable KBMC_ADMIN_BIND du service kbmc.service', '443; KBMC_ADMIN_BIND variable of kbmc.service')},
    {'id': 'bmc-https', 'src': ('Outils et opérateurs', 'Tools and operators'),
     'dst': ('IP dédiée de chaque BMC', 'Dedicated IP of each BMC'), 'port': '443', 'proto': 'TCP', 'sens': 'in',
     'svc': ('Interface web, Redfish, console virtuelle (WebSocket), téléversement d\'image',
             'Web interface, Redfish, virtual console (WebSocket), image upload'),
     'oblig': True, 'chiffre': ('TLS (certificat propre à la BMC)', 'TLS (certificate of the BMC)'),
     'regle': ('443 ; bmcs[].services.https_port de kbmc-config', '443; bmcs[].services.https_port in kbmc-config')},
    {'id': 'bmc-ssh', 'src': ('Outils et opérateurs', 'Tools and operators'),
     'dst': ('IP dédiée de chaque BMC', 'Dedicated IP of each BMC'), 'port': '22', 'proto': 'TCP', 'sens': 'in',
     'svc': ('CLI SSH : racadm, SMASH CLP (iLO), CLI Lenovo ; console série (vsp, console 1)',
             'SSH CLI: racadm, SMASH CLP (iLO), Lenovo CLI; serial console (vsp, console 1)'),
     'oblig': False, 'chiffre': ('SSH', 'SSH'),
     'regle': ('22 ; bmcs[].services.ssh / ssh_port de kbmc-config', '22; bmcs[].services.ssh / ssh_port in kbmc-config')},
    {'id': 'bmc-ipmi', 'src': ('Outils et opérateurs', 'Tools and operators'),
     'dst': ('IP dédiée de chaque BMC', 'Dedicated IP of each BMC'), 'port': '623', 'proto': 'UDP', 'sens': 'in',
     'svc': ('IPMI sur le LAN (RMCP+) : alimentation, bootdev, mc info, Serial over LAN',
             'IPMI over LAN (RMCP+): power, bootdev, mc info, Serial over LAN'),
     'oblig': False, 'chiffre': ('RMCP+ (suite de chiffrement 3, AES-128)', 'RMCP+ (cipher suite 3, AES-128)'),
     'regle': ('623 ; bmcs[].services.ipmi_lan / ipmi_port de kbmc-config',
               '623; bmcs[].services.ipmi_lan / ipmi_port in kbmc-config')},
    {'id': 'ping', 'src': ('Réseau d\'administration et des BMC', 'Administration and BMC networks'),
     'dst': ('Appliance et IP des BMC', 'Appliance and BMC IPs'), 'port': '—', 'proto': 'ICMP', 'sens': 'in',
     'svc': ('Ping (echo) ; l\'appliance vérifie aussi qu\'une IP est libre par ping et ARP avant de l\'attribuer',
             'Ping (echo); the appliance also checks that an IP is free with ping and ARP before assigning it'),
     'oblig': False, 'chiffre': ('non', 'no'), 'regle': ('appliance/nftables.conf', 'appliance/nftables.conf')},
    {'id': 'vcenter', 'src': ('Appliance', 'Appliance'), 'dst': ('vCenter', 'vCenter'), 'port': '443', 'proto': 'TCP',
     'sens': 'out', 'svc': ('API vSphere (SOAP) : alimentation, démarrage, lecteur CD ; dépôt des images et captures '
                            'd\'écran sur le datastore (/folder)',
                            'vSphere API (SOAP): power, boot, CD drive; image and screenshot transfer to the datastore '
                            '(/folder)'),
     'oblig': True, 'chiffre': ('TLS (empreinte épinglée)', 'TLS (pinned fingerprint)'),
     'regle': ('443 ; hypervisors[].port de kbmc-config', '443; hypervisors[].port in kbmc-config')},
    {'id': 'webmks', 'src': ('Appliance', 'Appliance'), 'dst': ('Hôte ESXi de la VM', 'ESXi host of the VM'),
     'port': '443', 'proto': 'TCP', 'sens': 'out',
     'svc': ('Console de la VM (ticket WebMKS) relayée vers la console virtuelle de la BMC',
             'VM console (WebMKS ticket) relayed to the virtual console of the BMC'),
     'oblig': False, 'chiffre': ('TLS', 'TLS'),
     'regle': ('port du ticket remis par vSphere (443)', 'port of the ticket issued by vSphere (443)')},
    {'id': 'serie', 'src': ('Appliance', 'Appliance'), 'dst': ('Hôte ESXi de la VM', 'ESXi host of the VM'),
     'port': 'sol_port', 'proto': 'TCP', 'sens': 'out',
     'svc': ('Port série réseau de la VM (SOL IPMI, vsp, console 1) ; règle « remoteSerialPort » du pare-feu ESXi',
             'VM network serial port (IPMI SOL, vsp, console 1); ESXi firewall rule “remoteSerialPort”'),
     'oblig': False, 'chiffre': ('non (TCP brut)', 'no (raw TCP)'),
     'regle': ('aucun par défaut ; bmcs[].sol_port de kbmc-config (1024-65535)',
               'none by default; bmcs[].sol_port in kbmc-config (1024-65535)')},
    {'id': 'media-http', 'src': ('Appliance', 'Appliance'), 'dst': ('Serveur d\'images', 'Image server'),
     'port': '80, 443', 'proto': 'TCP', 'sens': 'out',
     'svc': ('Média virtuel par HTTP ou HTTPS (téléchargé une fois dans le cache)',
             'Virtual media over HTTP or HTTPS (downloaded once into the cache)'),
     'oblig': False, 'chiffre': ('HTTP non, HTTPS oui', 'HTTP no, HTTPS yes'),
     'regle': ('port de l\'URL de l\'image', 'port in the image URL')},
    {'id': 'media-nfs', 'src': ('Appliance', 'Appliance'), 'dst': ('Serveur d\'images', 'Image server'),
     'port': '2049 (111)', 'proto': 'TCP', 'sens': 'out',
     'svc': ('Média virtuel par NFS (nfs-cp de libnfs) ; 111 (portmapper) pour un export NFSv3',
             'Virtual media over NFS (libnfs nfs-cp); 111 (portmapper) for an NFSv3 export'),
     'oblig': False, 'chiffre': ('non', 'no'), 'regle': ('serveur NFS', 'NFS server')},
    {'id': 'media-smb', 'src': ('Appliance', 'Appliance'), 'dst': ('Serveur d\'images', 'Image server'),
     'port': '445', 'proto': 'TCP', 'sens': 'out',
     'svc': ('Média virtuel par CIFS / SMB (smbclient)', 'Virtual media over CIFS / SMB (smbclient)'),
     'oblig': False, 'chiffre': ('chiffrement SMB 3 si le serveur l\'exige', 'SMB 3 encryption if the server requires it'),
     'regle': ('serveur SMB', 'SMB server')},
    {'id': 'dhcp', 'src': ('Appliance', 'Appliance'), 'dst': ('Serveur DHCP', 'DHCP server'), 'port': '67 → 68',
     'proto': 'UDP', 'sens': 'out', 'svc': ('Adresse d\'administration par DHCP (au premier démarrage)',
                                          'Administration address by DHCP (at first boot)'),
     'oblig': False, 'chiffre': ('non', 'no'),
     'regle': ('désactivé par une adresse statique (network.admin de kbmc-config)',
               'disabled by a static address (network.admin in kbmc-config)')},
    {'id': 'dns', 'src': ('Appliance', 'Appliance'), 'dst': ('Serveurs DNS', 'DNS servers'), 'port': '53',
     'proto': 'TCP+UDP', 'sens': 'out', 'svc': ('Résolution des noms (vCenter, hôtes ESXi, serveurs d\'images)',
                                              'Name resolution (vCenter, ESXi hosts, image servers)'),
     'oblig': False, 'chiffre': ('non', 'no'), 'regle': ('network.admin.dns de kbmc-config', 'network.admin.dns in kbmc-config')},
    {'id': 'ntp', 'src': ('Appliance', 'Appliance'), 'dst': ('Serveurs NTP', 'NTP servers'), 'port': '123',
     'proto': 'UDP', 'sens': 'out', 'svc': ('Heure du système (systemd-timesyncd)', 'System time (systemd-timesyncd)'),
     'oblig': False, 'chiffre': ('non', 'no'), 'regle': ('system.ntp de kbmc-config', 'system.ntp in kbmc-config')},
    {'id': 'keycloak', 'src': ('Appliance', 'Appliance'), 'dst': ('Keycloak', 'Keycloak'), 'port': '443',
     'proto': 'TCP', 'sens': 'out', 'svc': ('Connexion Keycloak (OIDC) : découverte, clés JWKS, échange du code',
                                          'Keycloak (OIDC) sign-in: discovery, JWKS keys, code exchange'),
     'oblig': False, 'chiffre': ('oui (TLS)', 'yes (TLS)'),
     'regle': ('access.oidc.issuer de kbmc-config (Accès & sécurité)', 'access.oidc.issuer in kbmc-config (Access & security)')},
    {'id': 'ldaps', 'src': ('Appliance', 'Appliance'), 'dst': ('Contrôleurs Active Directory', 'Active Directory controllers'),
     'port': '636 (389 StartTLS)', 'proto': 'TCP', 'sens': 'out',
     'svc': ('Connexion Active Directory (LDAPS)', 'Active Directory sign-in (LDAPS)'),
     'oblig': False, 'chiffre': ('oui (TLS)', 'yes (TLS)'),
     'regle': ('access.ad.servers de kbmc-config (Accès & sécurité)', 'access.ad.servers in kbmc-config (Access & security)')},
    {'id': 'smtp', 'src': ('Appliance', 'Appliance'), 'dst': ('Serveur SMTP', 'SMTP server'), 'port': '587, 465, 25',
     'proto': 'TCP', 'sens': 'out', 'svc': ('Alertes par e-mail', 'E-mail alerts'),
     'oblig': False, 'chiffre': ('STARTTLS / TLS (au choix)', 'STARTTLS / TLS (selectable)'),
     'regle': ('alerts.host / alerts.port de kbmc-config (Alertes)', 'alerts.host / alerts.port in kbmc-config (Alerts)')},
    {'id': 'syslog', 'src': ('Appliance', 'Appliance'), 'dst': ('Serveur syslog', 'Syslog server'), 'port': '514 (6514 TLS)',
     'proto': 'TCP+UDP', 'sens': 'out', 'svc': ('Journaux du service et audit (RFC 5424)', 'Service logs and audit (RFC 5424)'),
     'oblig': False, 'chiffre': ('TLS (au choix)', 'TLS (selectable)'),
     'regle': ('syslog.host / syslog.port de kbmc-config (Journaux)', 'syslog.host / syslog.port in kbmc-config (Logs)')},
    {'id': 'maj', 'src': ('Appliance', 'Appliance'), 'dst': ('Source des mises à jour (GitHub, GitLab, HTTP)',
                                                               'Update source (GitHub, GitLab, HTTP)'),
     'port': '443 (80)', 'proto': 'TCP', 'sens': 'out', 'svc': ('Vérification et téléchargement des mises à jour',
                                                                'Update check and download'),
     'oblig': False, 'chiffre': ('oui (HTTPS ; archive contrôlée par SHA256SUMS)', 'yes (HTTPS; archive checked against SHA256SUMS)'),
     'regle': ('updates.source / updates.url de kbmc-config (Mises à jour)', 'updates.source / updates.url in kbmc-config (Updates)')},
]
# Développement (poste sans alias IP, tools/essais/dev-serve.sh) — jamais dans l'OVA.
DEV = [
    {'id': 'dev-admin', 'port': '8445', 'proto': 'TCP', 'svc': ('Administration (dev-serve.sh, 2e argument)',
                                                                'Administration (dev-serve.sh, 2nd argument)')},
    {'id': 'dev-https', 'port': '9000 + n', 'proto': 'TCP', 'svc': ('HTTPS de la BMC n (KBMC_DEV_PORTS)',
                                                                    'HTTPS of BMC n (KBMC_DEV_PORTS)')},
    {'id': 'dev-ssh', 'port': '9100 + n', 'proto': 'TCP', 'svc': ('SSH de la BMC n', 'SSH of BMC n')},
    {'id': 'dev-ipmi', 'port': '9200 + n', 'proto': 'UDP', 'svc': ('IPMI de la BMC n', 'IPMI of BMC n')},
    {'id': 'dev-iso', 'port': '8780', 'proto': 'TCP', 'svc': ('Serveur d\'images des essais (tools/essais/serveur-iso.py)',
                                                              'Test image server (tools/essais/serveur-iso.py)')},
]

TXT = {
    'fr': {'src': 'Source', 'dst': 'Destination', 'port': 'Port', 'proto': 'Protocole', 'sens': 'Sens',
           'svc': 'Service', 'oblig': 'Requis', 'chiffre': 'Chiffré', 'regle': 'Défaut et réglage', 'in': 'entrant',
           'out': 'sortant', 'oui': 'obligatoire', 'non': 'facultatif', 'titre': 'Ports et flux réseau',
           'dev': 'Ports de développement (poste de développement seulement, jamais dans l\'OVA)',
           'mode_alias': 'Appliance seule, BMC en alias IP sur la carte d\'administration',
           'mode_vlan': 'BMC sur un VLAN dédié (seconde carte ou sous-interface 802.1Q)',
           'mode_fw': 'Pare-feu entre la zone des outils et la zone des hyperviseurs',
           'leg_tcp': 'TCP', 'leg_udp': 'UDP', 'poste': 'Poste d\'administration', 'outils': 'Outils et opérateurs',
           'outils_s': 'navigateur, Redfish, ipmitool, Ansible', 'adm': 'Administration', 'bmcs': 'BMC simulées',
           'bmcs_s': 'une IP dédiée chacune', 'moteur': 'Service kbmc', 'moteur_s': 'client vSphere, cache de médias',
           'vc': 'vCenter', 'esxi': 'Hôte ESXi', 'esxi_s': 'VM liées', 'media': 'Serveur d\'images',
           'media_s': 'HTTP(S), NFS, SMB', 'appliance': 'Appliance kbmc', 'vlan': 'VLAN des BMC (hors bande)',
           'reseau_adm': 'Réseau d\'administration', 'zone_outils': 'Zone des outils', 'zone_hyp': 'Zone des hyperviseurs',
           'pf': 'Pare-feu', 'pf_s': 'règles de l\'annexe', 'carte1': 'carte 1', 'carte2': 'carte 2 ou VLAN',
           'infra': 'DNS, NTP', 'infra_s': 'services réseau'},
    'en': {'src': 'Source', 'dst': 'Destination', 'port': 'Port', 'proto': 'Protocol', 'sens': 'Direction',
           'svc': 'Service', 'oblig': 'Required', 'chiffre': 'Encrypted', 'regle': 'Default and setting', 'in': 'inbound',
           'out': 'outbound', 'oui': 'required', 'non': 'optional', 'titre': 'Ports and network flows',
           'dev': 'Development ports (development workstation only, never in the OVA)',
           'mode_alias': 'Appliance alone, BMCs as IP aliases on the administration NIC',
           'mode_vlan': 'BMCs on a dedicated VLAN (second NIC or 802.1Q sub-interface)',
           'mode_fw': 'Firewall between the tools zone and the hypervisor zone',
           'leg_tcp': 'TCP', 'leg_udp': 'UDP', 'poste': 'Admin workstation', 'outils': 'Tools and operators',
           'outils_s': 'browser, Redfish, ipmitool, Ansible', 'adm': 'Administration', 'bmcs': 'Simulated BMCs',
           'bmcs_s': 'one dedicated IP each', 'moteur': 'kbmc service', 'moteur_s': 'vSphere client, media cache',
           'vc': 'vCenter', 'esxi': 'ESXi host', 'esxi_s': 'linked VMs', 'media': 'Image server',
           'media_s': 'HTTP(S), NFS, SMB', 'appliance': 'kbmc appliance', 'vlan': 'BMC VLAN (out of band)',
           'reseau_adm': 'Administration network', 'zone_outils': 'Tools zone', 'zone_hyp': 'Hypervisor zone',
           'pf': 'Firewall', 'pf_s': 'rules in the appendix', 'carte1': 'NIC 1', 'carte2': 'NIC 2 or VLAN',
           'infra': 'DNS, NTP', 'infra_s': 'network services'},
}
MODES = ('alias', 'vlan', 'pare-feu')


def _i(v, langue):
    return v[0 if langue == 'fr' else 1] if isinstance(v, tuple) else v


def lignes(langue: str = 'fr') -> list[dict]:
    L = TXT[langue]
    return [{'id': f['id'], 'src': _i(f['src'], langue), 'dst': _i(f['dst'], langue), 'port': f['port'],
             'proto': f['proto'], 'sens': L[f['sens']], 'svc': _i(f['svc'], langue),
             'oblig': L['oui'] if f['oblig'] else L['non'], 'chiffre': _i(f['chiffre'], langue),
             'regle': _i(f['regle'], langue)} for f in FLUX]


COLONNES = ('src', 'dst', 'port', 'proto', 'sens', 'svc', 'oblig', 'chiffre', 'regle')


def tableau_md(langue: str = 'fr') -> str:
    L = TXT[langue]
    s = '| ' + ' | '.join(L[c] for c in COLONNES) + ' |\n|' + '---|' * len(COLONNES) + '\n'
    for x in lignes(langue):
        s += '| ' + ' | '.join(str(x[c]).replace('|', '\\|') for c in COLONNES) + ' |\n'
    s += f'\n**{L["dev"]}**\n\n| {L["port"]} | {L["proto"]} | {L["svc"]} |\n|---|---|---|\n'
    for d in DEV:
        s += f'| {d["port"]} | {d["proto"]} | {_i(d["svc"], langue)} |\n'
    return s


def tableau_html(langue: str = 'fr') -> str:
    L = TXT[langue]
    s = '<table class="ports"><thead><tr>' + ''.join(f'<th>{escape(L[c])}</th>' for c in COLONNES) + '</tr></thead><tbody>'
    for x in lignes(langue):
        s += f'<tr class="p-{x["proto"].lower().replace("+", "-")}">' + ''.join(
            f'<td>{escape(str(x[c]))}</td>' for c in COLONNES) + '</tr>'
    s += f'</tbody></table><h3>{escape(L["dev"])}</h3><table class="ports"><thead><tr><th>{L["port"]}</th>' \
         f'<th>{L["proto"]}</th><th>{L["svc"]}</th></tr></thead><tbody>'
    for d in DEV:
        s += f'<tr><td>{escape(d["port"])}</td><td>{d["proto"]}</td><td>{escape(_i(d["svc"], langue))}</td></tr>'
    return s + '</tbody></table>'


# ---------------------------------------------------------------- règles de pare-feu (annexe)
_NFT = """# {c0}
# {c1}
# {c2}
# {c3}
define OUTILS    = {{ 192.0.2.0/24 }}
define ADMIN     = 198.51.100.10
define BMCS      = {{ 198.51.100.21-198.51.100.60 }}
define APPLIANCE = 198.51.100.10
define VCENTER   = 203.0.113.5
define ESXI      = {{ 203.0.113.11, 203.0.113.12 }}
define IMAGES    = {{ 203.0.113.50 }}
define SOL       = {{ 50021-50060 }}

table inet kbmc {{
  chain transit {{
    type filter hook forward priority 0; policy drop;
    ct state established,related accept
    ct state invalid drop
    # {c4}
    ip saddr $OUTILS ip daddr $ADMIN tcp dport 443 accept comment "{k0}"
    ip saddr $OUTILS ip daddr $BMCS tcp dport {{ 443, 22 }} accept comment "{k1}"
    ip saddr $OUTILS ip daddr $BMCS udp dport 623 accept comment "{k2}"
    ip saddr $OUTILS ip daddr {{ $ADMIN, $BMCS }} icmp type echo-request accept
    # {c5}
    ip saddr $APPLIANCE ip daddr $VCENTER tcp dport 443 accept comment "{k3}"
    ip saddr $APPLIANCE ip daddr $ESXI tcp dport 443 accept comment "{k4}"
    ip saddr $APPLIANCE ip daddr $ESXI tcp dport $SOL accept comment "{k5}"
    ip saddr $APPLIANCE ip daddr $IMAGES tcp dport {{ 80, 443, 445, 2049, 111 }} accept comment "{k6}"
    ip saddr $APPLIANCE ip daddr $IMAGES udp dport 111 accept comment "{k7}"
  }}
}}
"""
_NFT_TXT = {
    'fr': dict(c0="Pare-feu placé entre la zone des outils, l'appliance kbmc et la zone des hyperviseurs (nftables).",
               c1='Adresses à remplacer : OUTILS (postes et serveurs d\'outils), ADMIN (IP d\'administration de',
               c2="l'appliance), BMCS (IP dédiées des BMC), APPLIANCE (adresse source de l'appliance), VCENTER, ESXI (hôtes",
               c3="des VM liées), IMAGES (serveurs d'images), SOL (ports série réseau déclarés, sol_port).",
               c4='outils -> appliance', c5='appliance -> hyperviseurs et images',
               k0='administration HTTPS', k1='BMC : web, Redfish, console, SSH', k2='BMC : IPMI RMCP+, SOL',
               k3='API vSphere, datastore', k4='console WebMKS', k5='port série réseau des VM (SOL)',
               k6='média virtuel', k7='portmapper NFSv3'),
    'en': dict(c0='Firewall placed between the tools zone, the kbmc appliance and the hypervisor zone (nftables).',
               c1='Addresses to replace: OUTILS (tool workstations and servers), ADMIN (administration IP of the',
               c2='appliance), BMCS (dedicated BMC IPs), APPLIANCE (source address of the appliance), VCENTER, ESXI (hosts',
               c3='of the linked VMs), IMAGES (image servers), SOL (declared network serial ports, sol_port).',
               c4='tools -> appliance', c5='appliance -> hypervisors and images',
               k0='administration HTTPS', k1='BMC: web, Redfish, console, SSH', k2='BMC: IPMI RMCP+, SOL',
               k3='vSphere API, datastore', k4='WebMKS console', k5='VM network serial port (SOL)',
               k6='virtual media', k7='NFSv3 portmapper'),
}


def nftables(langue: str = 'fr') -> str:
    return _NFT.format(**_NFT_TXT[langue])


# (source, destination, port, protocole, action) — textes FR, EN
GENERIQUE = [
    (('Zone des outils', 'Tools zone'), ('IP d\'administration', 'Administration IP'), '443', 'TCP',
     ('autoriser', 'allow')),
    (('Zone des outils', 'Tools zone'), ('IP des BMC', 'BMC IPs'), '443, 22', 'TCP', ('autoriser', 'allow')),
    (('Zone des outils', 'Tools zone'), ('IP des BMC', 'BMC IPs'), '623', 'UDP', ('autoriser', 'allow')),
    (('Appliance', 'Appliance'), ('vCenter', 'vCenter'), '443', 'TCP', ('autoriser', 'allow')),
    (('Appliance', 'Appliance'), ('Hôtes ESXi', 'ESXi hosts'), '443', 'TCP', ('autoriser (console)', 'allow (console)')),
    (('Appliance', 'Appliance'), ('Hôtes ESXi', 'ESXi hosts'), ('sol_port déclarés', 'declared sol_port'), 'TCP',
     ('autoriser (SOL, facultatif)', 'allow (SOL, optional)')),
    (('Appliance', 'Appliance'), ('Serveurs d\'images', 'Image servers'), '80, 443, 445, 2049, 111', 'TCP',
     ('autoriser (selon le protocole)', 'allow (by protocol)')),
    (('Appliance', 'Appliance'), ('Serveurs d\'images', 'Image servers'), '111', 'UDP',
     ('autoriser (NFSv3)', 'allow (NFSv3)')),
    (('Appliance', 'Appliance'), ('DNS / NTP', 'DNS / NTP'), '53 / 123', 'TCP+UDP / UDP', ('autoriser', 'allow')),
    (('Appliance', 'Appliance'), ('Keycloak, contrôleurs AD', 'Keycloak, AD controllers'), '443, 636', 'TCP',
     ('autoriser (accès centralisé, facultatif)', 'allow (central access, optional)')),
    (('Appliance', 'Appliance'), ('Serveur SMTP, serveur syslog', 'SMTP server, syslog server'), '587 / 514', 'TCP / UDP',
     ('autoriser (alertes, journaux, facultatif)', 'allow (alerts, logs, optional)')),
    (('Appliance', 'Appliance'), ('Source des mises à jour', 'Update source'), '443', 'TCP',
     ('autoriser (mises à jour, facultatif)', 'allow (updates, optional)')),
    (('toute source', 'any source'), ('toute destination', 'any destination'), ('tout', 'any'), ('tout', 'any'),
     ('refuser', 'deny')),
]
_GEN_TETE = {'fr': ('Source', 'Destination', 'Port', 'Protocole', 'Action'),
             'en': ('Source', 'Destination', 'Port', 'Protocol', 'Action')}


def generique(langue: str = 'fr') -> list[list[str]]:
    return [[_i(v, langue) for v in r] for r in GENERIQUE]


def generique_md(langue: str = 'fr') -> str:
    return ('| ' + ' | '.join(_GEN_TETE[langue]) + ' |\n|---|---|---|---|---|\n'
            + ''.join('| ' + ' | '.join(r) + ' |\n' for r in generique(langue)))


def generique_html(langue: str = 'fr') -> str:
    return ('<table class="ports"><thead><tr>' + ''.join(f'<th>{escape(x)}</th>' for x in _GEN_TETE[langue])
            + '</tr></thead><tbody>' + ''.join('<tr>' + ''.join(f'<td>{escape(x)}</td>' for x in r) + '</tr>'
                                               for r in generique(langue)) + '</tbody></table>')


# ---------------------------------------------------------------- schémas des modes de déploiement
STYLE_PORTS = ('.k-tcp{stroke:var(--k-acc);stroke-width:1.8;fill:none}'
               '.k-udp{stroke:var(--k-ok);stroke-width:1.8;fill:none;stroke-dasharray:7 5}'
               '.k-zp{fill:none;stroke:var(--k-bord);stroke-width:1.2;stroke-dasharray:3 4}')


def _lien(P, de, vers, cd, cv, et, proto, fd=.5, fv=.5, dy=-6, par=()):
    """Lien TCP (trait plein) ou UDP (tirets) ; libellé au-dessus du plus long segment horizontal du tracé."""
    P.lien(de, vers, cd, cv, '', f'k-lien {"k-udp" if proto == "UDP" else "k-tcp"}', fd, fv, dy, par)
    if not et:
        return
    pts = [P._bord(de, cd, fd), *par, P._bord(vers, cv, fv)]
    segs = [(a, b) for a, b in zip(pts, pts[1:])]
    hor = [s for s in segs if abs(s[0][1] - s[1][1]) < abs(s[0][0] - s[1][0])] or segs
    (x1, y1), (x2, y2) = max(hor, key=lambda s: abs(s[1][0] - s[0][0]))
    P.texte((x1 + x2) / 2, (y1 + y2) / 2 + dy, et, 'k-et', 'middle')


def _legende(P, x, y, L):
    P.brut(f'<path class="k-tcp" d="M{x} {y} L{x + 44} {y}"/>')
    P.texte(x + 52, y + 4, L['leg_tcp'], 'k-et')
    P.brut(f'<path class="k-udp" d="M{x + 100} {y} L{x + 144} {y}"/>')
    P.texte(x + 152, y + 4, L['leg_udp'], 'k-et')


def _hyperviseurs(P, x, L):
    P.boite('vc', x, 92, 220, 64, L['vc'], '', 'hyp')
    P.boite('esxi', x, 220, 220, 64, L['esxi'], L['esxi_s'], 'serveur')
    P.boite('media', x, 348, 220, 64, L['media'], L['media_s'], 'disque')
    P.boite('infra', x, 462, 220, 56, L['infra'], L['infra_s'])


def schema(mode: str, langue: str = 'fr', theme: str | None = None) -> str:
    L = TXT[langue]
    P = Plan()
    H = 550
    if mode in ('alias', 'vlan'):
        W, x_hyp = 1240, 990
        _hyperviseurs(P, x_hyp, L)
        if mode == 'alias':
            titre = L['mode_alias']
            P.boite('poste', 20, 80, 270, 64, L['poste'], '', 'admin')
            P.boite('outils', 20, 290, 270, 96, L['outils'], schemas._coupe(L['outils_s'], 28), 'outil')
            sous_bmc = [L['bmcs_s'], f"alias IP ({L['carte1']})"]
        else:
            titre = L['mode_vlan']
            P.zone(10, 56, 300, 150, L['reseau_adm'])
            P.boite('poste', 20, 100, 270, 64, L['poste'], '', 'admin')
            P.zone(10, 236, 300, 190, L['vlan'])
            P.boite('outils', 20, 290, 270, 96, L['outils'], schemas._coupe(L['outils_s'], 28), 'outil')
            sous_bmc = [L['bmcs_s'], f"{L['carte2']} (network.oob)"]
        P.zone(390, 56, 400, 470, L['appliance'])
        P.boite('adm', 410, 96, 360, 64, L['adm'], L['carte1'], 'appliance')
        P.boite('bmcs', 410, 260, 360, 110, L['bmcs'], sous_bmc, 'bmc')
        P.boite('moteur', 410, 420, 360, 70, L['moteur'], L['moteur_s'], 'cache')
        _lien(P, 'poste', 'adm', 'd', 'g', '443/TCP', 'TCP', .5, .5)
        _lien(P, 'outils', 'bmcs', 'd', 'g', '443/TCP', 'TCP', .2, .25)
        _lien(P, 'outils', 'bmcs', 'd', 'g', '22/TCP', 'TCP', .5, .5)
        _lien(P, 'outils', 'bmcs', 'd', 'g', '623/UDP', 'UDP', .8, .75, dy=18)
        cols = (810, 830, 850)
        _lien(P, 'moteur', 'vc', 'd', 'g', '443/TCP', 'TCP', .2, .5, par=((cols[0], 434), (cols[0], 124)))
        _lien(P, 'moteur', 'esxi', 'd', 'g', '443, sol_port/TCP', 'TCP', .4, .5, par=((cols[1], 448), (cols[1], 252)))
        _lien(P, 'moteur', 'media', 'd', 'g', '80, 443, 445, 2049/TCP', 'TCP', .6, .5,
              par=((cols[2], 462), (cols[2], 380)))
        _lien(P, 'moteur', 'infra', 'd', 'g', '53, 123/UDP', 'UDP', .85, .5, dy=-8, par=((cols[2] + 20, 480), (cols[2] + 20, 490)))
    else:
        titre = L['mode_fw']
        W, x_hyp = 1640, 1390
        _hyperviseurs(P, x_hyp, L)
        P.zone(10, 56, 295, 470, L['zone_outils'])
        P.boite('poste', 20, 100, 280, 64, L['poste'], '', 'admin')
        P.boite('outils', 20, 280, 280, 96, L['outils'], schemas._coupe(L['outils_s'], 28), 'outil')
        P.boite('pf1', 410, 170, 120, 220, L['pf'], schemas._coupe(L['pf_s'], 12))
        P.zone(640, 56, 330, 470, L['appliance'])
        P.boite('adm', 655, 92, 300, 60, L['adm'], '', 'appliance')
        P.boite('bmcs', 655, 250, 300, 110, L['bmcs'], L['bmcs_s'], 'bmc')
        P.boite('moteur', 655, 420, 300, 70, L['moteur'], schemas._coupe(L['moteur_s'], 24), 'cache')
        P.boite('pf2', 1110, 100, 120, 420, L['pf'], schemas._coupe(L['pf_s'], 12))
        _lien(P, 'poste', 'pf1', 'd', 'g', '443/TCP', 'TCP', .5, .1)
        _lien(P, 'outils', 'pf1', 'd', 'g', '443, 22/TCP', 'TCP', .4, .55)
        _lien(P, 'outils', 'pf1', 'd', 'g', '623/UDP', 'UDP', .8, .9, dy=18)
        _lien(P, 'pf1', 'adm', 'd', 'g', '443/TCP', 'TCP', .1, .5, par=((560, 192), (560, 122)))
        _lien(P, 'pf1', 'bmcs', 'd', 'g', '443, 22/TCP', 'TCP', .5, .4)
        _lien(P, 'pf1', 'bmcs', 'd', 'g', '623/UDP', 'UDP', .9, .8, dy=18, par=((560, 368), (560, 338)))
        _lien(P, 'moteur', 'pf2', 'd', 'g', '80, 443, 445, 2049/TCP', 'TCP', .3, .79)
        _lien(P, 'moteur', 'pf2', 'd', 'g', '53, 123/UDP', 'UDP', .75, .9, dy=18)
        _lien(P, 'pf2', 'vc', 'd', 'g', '443/TCP', 'TCP', .06, .5)
        _lien(P, 'pf2', 'esxi', 'd', 'g', '443, sol_port/TCP', 'TCP', .36, .5)
        _lien(P, 'pf2', 'media', 'd', 'g', '80, 443, 445, 2049/TCP', 'TCP', .66, .5)
        _lien(P, 'pf2', 'infra', 'd', 'g', '53, 123/UDP', 'UDP', .93, .5)
        P.zone(x_hyp - 15, 56, 245, 470, L['zone_hyp'])
    _legende(P, W - 230, 30, L)
    s = _svg(W, H, str(P), titre, theme)
    return s.replace('</style>', STYLE_PORTS + '</style>', 1)


def ports_ecoute(config, lien_admin: str = 'auto') -> tuple[set[int], set[int]]:
    """Ports TCP et UDP en écoute sur l'appliance, donc ouverts par son pare-feu : administration et services des BMC
    déclarées (443, 22 et 623 toujours compris). lien_admin : valeur de KBMC_ADMIN_BIND (« auto » ou ip:port)."""
    tcp, udp = {22, 443}, {623}
    if lien_admin != 'auto':
        tcp.add(int(lien_admin.rpartition(':')[2]))
    for b in config.bmcs:
        s = b.services
        if s.https:
            tcp.add(s.https_port)
        if s.ssh:
            tcp.add(s.ssh_port)
        if s.ipmi_lan:
            udp.add(s.ipmi_port)
    return tcp, udp


SS = ['ss', '-H', '-tulpn']       # relevé interne : sockets TCP en écoute et UDP non connectées, sans résolution ;
#                                   le processus n'est nommé que pour les sockets du compte du service (kbmc)


def lire_ss(texte: str) -> list[dict]:
    """Lignes de « ss -H -tulpn » → [{proto, adresse, port, processus}] (adresses de bouclage comprises, IPv6 sans
    crochets ; processus vide quand ss ne peut pas le nommer)."""
    r = []
    for ligne in texte.splitlines():
        c = ligne.split()
        if len(c) < 5 or c[0] not in ('tcp', 'udp'):
            continue
        adresse, _, port = c[4].rpartition(':')
        if not port.isdigit():
            continue
        adresse = adresse.partition('%')[0].strip('[]')
        m = re.search(r'users:\(\("([^"]+)"', ligne)
        r.append({'proto': c[0].upper(), 'adresse': adresse, 'port': int(port), 'processus': m.group(1) if m else ''})
    return sorted(r, key=lambda x: (x['proto'], x['port'], x['adresse']))


def _bouclage(adresse: str) -> bool:
    return adresse.startswith('127.') or adresse == '::1'


def comparer(releve: list[dict], config, lien_admin: str = 'auto') -> dict:
    """Relevé interne comparé aux ports du tableau (ports_ecoute) : ports attendus absents du relevé et ports en écoute
    hors du tableau (adresses de bouclage exclues : elles ne sont pas joignables du réseau)."""
    tcp, udp = ports_ecoute(config, lien_admin)
    attendus = {('TCP', p) for p in tcp} | {('UDP', p) for p in udp}
    vus = {(x['proto'], x['port']) for x in releve if not _bouclage(x['adresse'])}
    return {'attendus': [{'proto': a, 'port': p} for a, p in sorted(attendus)],
            'manquants': [{'proto': a, 'port': p} for a, p in sorted(attendus - vus)],
            'inattendus': [{'proto': a, 'port': p} for a, p in sorted(vus - attendus)]}


def donnees(langue: str = 'fr') -> dict:
    """Contenu de la page « Ports » de l'interface d'administration (GET /api/ports)."""
    L = TXT[langue]
    return {'colonnes': [{'id': c, 'nom': L[c]} for c in COLONNES], 'flux': lignes(langue),
            'dev': [{'port': d['port'], 'proto': d['proto'], 'svc': _i(d['svc'], langue)} for d in DEV],
            'dev_titre': L['dev'],
            'modes': [{'id': m, 'titre': L['mode_' + {'alias': 'alias', 'vlan': 'vlan', 'pare-feu': 'fw'}[m]],
                       'svg': f'/api/ports/{m}.svg?langue={langue}'} for m in MODES],
            'nftables': nftables(langue), 'generique': {'colonnes': list(_GEN_TETE[langue]), 'lignes': generique(langue)}}


def tous(langue: str = 'fr', theme: str | None = None) -> dict:
    return {m: schema(m, langue, theme) for m in MODES}


__all__ = ['FLUX', 'DEV', 'TXT', 'MODES', 'COLONNES', 'GENERIQUE', 'lignes', 'tableau_md', 'tableau_html', 'nftables',
           'generique', 'generique_md', 'generique_html', 'schema', 'tous', 'donnees']
