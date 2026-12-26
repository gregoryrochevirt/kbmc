# Ports et flux réseau de kbmc

<!-- Fichier généré par tools/docs/ports.py à partir de kbmc/ports.py : ne pas modifier à la main. -->

Tous les flux de l'appliance kbmc, relevés dans le code et contrôlés par « ss -tulpn » sur l'appliance. Le pare-feu de l'appliance (nftables) n'ouvre que les ports d'écoute des BMC déclarées, recalculés à chaque modification de la configuration ; tout le reste entrant est refusé.

La même page est servie par l'interface d'administration (menu **Ports**), en français ou en anglais, thème clair ou sombre ; la version autonome est [ports.html](ports.html).

## Modes de déploiement

### Appliance seule, BMC en alias IP sur la carte d'administration

![alias](schemas/ports-alias-fr.svg)

### BMC sur un VLAN dédié (seconde carte ou sous-interface 802.1Q)

![vlan](schemas/ports-vlan-fr.svg)

### Pare-feu entre la zone des outils et la zone des hyperviseurs

![pare-feu](schemas/ports-pare-feu-fr.svg)

Trait plein : TCP ; tirets : UDP. Chaque flèche va de l'initiateur de la connexion vers le port d'écoute.

## Tableau des flux

| Source | Destination | Port | Protocole | Sens | Service | Requis | Chiffré | Défaut et réglage |
|---|---|---|---|---|---|---|---|---|
| Poste d'administration | Appliance — IP d'administration | 443 | TCP | entrant | Interface et API d'administration (HTTPS) | obligatoire | TLS | 443 ; variable KBMC_ADMIN_BIND du service kbmc.service |
| Outils et opérateurs | IP dédiée de chaque BMC | 443 | TCP | entrant | Interface web, Redfish, console virtuelle (WebSocket), téléversement d'image | obligatoire | TLS (certificat propre à la BMC) | 443 ; bmcs[].services.https_port de kbmc-config |
| Outils et opérateurs | IP dédiée de chaque BMC | 22 | TCP | entrant | CLI SSH : racadm, SMASH CLP (iLO), CLI Lenovo ; console série (vsp, console 1) | facultatif | SSH | 22 ; bmcs[].services.ssh / ssh_port de kbmc-config |
| Outils et opérateurs | IP dédiée de chaque BMC | 623 | UDP | entrant | IPMI sur le LAN (RMCP+) : alimentation, bootdev, mc info, Serial over LAN | facultatif | RMCP+ (suite de chiffrement 3, AES-128) | 623 ; bmcs[].services.ipmi_lan / ipmi_port de kbmc-config |
| Réseau d'administration et des BMC | Appliance et IP des BMC | — | ICMP | entrant | Ping (echo) ; l'appliance vérifie aussi qu'une IP est libre par ping et ARP avant de l'attribuer | facultatif | non | appliance/nftables.conf |
| Appliance | vCenter | 443 | TCP | sortant | API vSphere (SOAP) : alimentation, démarrage, lecteur CD ; dépôt des images et captures d'écran sur le datastore (/folder) | obligatoire | TLS (empreinte épinglée) | 443 ; hypervisors[].port de kbmc-config |
| Appliance | Hôte ESXi de la VM | 443 | TCP | sortant | Console de la VM (ticket WebMKS) relayée vers la console virtuelle de la BMC | facultatif | TLS | port du ticket remis par vSphere (443) |
| Appliance | Hôte ESXi de la VM | sol_port | TCP | sortant | Port série réseau de la VM (SOL IPMI, vsp, console 1) ; règle « remoteSerialPort » du pare-feu ESXi | facultatif | non (TCP brut) | aucun par défaut ; bmcs[].sol_port de kbmc-config (1024-65535) |
| Appliance | Serveur d'images | 80, 443 | TCP | sortant | Média virtuel par HTTP ou HTTPS (téléchargé une fois dans le cache) | facultatif | HTTP non, HTTPS oui | port de l'URL de l'image |
| Appliance | Serveur d'images | 2049 (111) | TCP | sortant | Média virtuel par NFS (nfs-cp de libnfs) ; 111 (portmapper) pour un export NFSv3 | facultatif | non | serveur NFS |
| Appliance | Serveur d'images | 445 | TCP | sortant | Média virtuel par CIFS / SMB (smbclient) | facultatif | chiffrement SMB 3 si le serveur l'exige | serveur SMB |
| Appliance | Serveur DHCP | 67 → 68 | UDP | sortant | Adresse d'administration par DHCP (au premier démarrage) | facultatif | non | désactivé par une adresse statique (network.admin de kbmc-config) |
| Appliance | Serveurs DNS | 53 | TCP+UDP | sortant | Résolution des noms (vCenter, hôtes ESXi, serveurs d'images) | facultatif | non | network.admin.dns de kbmc-config |
| Appliance | Serveurs NTP | 123 | UDP | sortant | Heure du système (systemd-timesyncd) | facultatif | non | system.ntp de kbmc-config |
| Appliance | Keycloak | 443 | TCP | sortant | Connexion Keycloak (OIDC) : découverte, clés JWKS, échange du code | facultatif | oui (TLS) | access.oidc.issuer de kbmc-config (Accès & sécurité) |
| Appliance | Contrôleurs Active Directory | 636 (389 StartTLS) | TCP | sortant | Connexion Active Directory (LDAPS) | facultatif | oui (TLS) | access.ad.servers de kbmc-config (Accès & sécurité) |
| Appliance | Serveur SMTP | 587, 465, 25 | TCP | sortant | Alertes par e-mail | facultatif | STARTTLS / TLS (au choix) | alerts.host / alerts.port de kbmc-config (Alertes) |
| Appliance | Serveur syslog | 514 (6514 TLS) | TCP+UDP | sortant | Journaux du service et audit (RFC 5424) | facultatif | TLS (au choix) | syslog.host / syslog.port de kbmc-config (Journaux) |
| Appliance | Source des mises à jour (GitHub, GitLab, HTTP) | 443 (80) | TCP | sortant | Vérification et téléchargement des mises à jour | facultatif | oui (HTTPS ; archive contrôlée par SHA256SUMS) | updates.source / updates.url de kbmc-config (Mises à jour) |

**Ports de développement (poste de développement seulement, jamais dans l'OVA)**

| Port | Protocole | Service |
|---|---|---|
| 8445 | TCP | Administration (dev-serve.sh, 2e argument) |
| 9000 + n | TCP | HTTPS de la BMC n (KBMC_DEV_PORTS) |
| 9100 + n | TCP | SSH de la BMC n |
| 9200 + n | UDP | IPMI de la BMC n |
| 8780 | TCP | Serveur d'images des essais (tools/essais/serveur-iso.py) |

## Annexe : règles de pare-feu

Règles prêtes à copier pour un pare-feu placé entre la zone des outils, l'appliance et la zone des hyperviseurs (troisième mode). Adapter les adresses ; retirer les lignes des flux facultatifs non utilisés.

### nftables

```nft
# Pare-feu placé entre la zone des outils, l'appliance kbmc et la zone des hyperviseurs (nftables).
# Adresses à remplacer : OUTILS (postes et serveurs d'outils), ADMIN (IP d'administration de
# l'appliance), BMCS (IP dédiées des BMC), APPLIANCE (adresse source de l'appliance), VCENTER, ESXI (hôtes
# des VM liées), IMAGES (serveurs d'images), SOL (ports série réseau déclarés, sol_port).
define OUTILS    = { 192.0.2.0/24 }
define ADMIN     = 198.51.100.10
define BMCS      = { 198.51.100.21-198.51.100.60 }
define APPLIANCE = 198.51.100.10
define VCENTER   = 203.0.113.5
define ESXI      = { 203.0.113.11, 203.0.113.12 }
define IMAGES    = { 203.0.113.50 }
define SOL       = { 50021-50060 }

table inet kbmc {
  chain transit {
    type filter hook forward priority 0; policy drop;
    ct state established,related accept
    ct state invalid drop
    # outils -> appliance
    ip saddr $OUTILS ip daddr $ADMIN tcp dport 443 accept comment "administration HTTPS"
    ip saddr $OUTILS ip daddr $BMCS tcp dport { 443, 22 } accept comment "BMC : web, Redfish, console, SSH"
    ip saddr $OUTILS ip daddr $BMCS udp dport 623 accept comment "BMC : IPMI RMCP+, SOL"
    ip saddr $OUTILS ip daddr { $ADMIN, $BMCS } icmp type echo-request accept
    # appliance -> hyperviseurs et images
    ip saddr $APPLIANCE ip daddr $VCENTER tcp dport 443 accept comment "API vSphere, datastore"
    ip saddr $APPLIANCE ip daddr $ESXI tcp dport 443 accept comment "console WebMKS"
    ip saddr $APPLIANCE ip daddr $ESXI tcp dport $SOL accept comment "port série réseau des VM (SOL)"
    ip saddr $APPLIANCE ip daddr $IMAGES tcp dport { 80, 443, 445, 2049, 111 } accept comment "média virtuel"
    ip saddr $APPLIANCE ip daddr $IMAGES udp dport 111 accept comment "portmapper NFSv3"
  }
}
```

### Table générique

| Source | Destination | Port | Protocole | Action |
|---|---|---|---|---|
| Zone des outils | IP d'administration | 443 | TCP | autoriser |
| Zone des outils | IP des BMC | 443, 22 | TCP | autoriser |
| Zone des outils | IP des BMC | 623 | UDP | autoriser |
| Appliance | vCenter | 443 | TCP | autoriser |
| Appliance | Hôtes ESXi | 443 | TCP | autoriser (console) |
| Appliance | Hôtes ESXi | sol_port déclarés | TCP | autoriser (SOL, facultatif) |
| Appliance | Serveurs d'images | 80, 443, 445, 2049, 111 | TCP | autoriser (selon le protocole) |
| Appliance | Serveurs d'images | 111 | UDP | autoriser (NFSv3) |
| Appliance | DNS / NTP | 53 / 123 | TCP+UDP / UDP | autoriser |
| Appliance | Keycloak, contrôleurs AD | 443, 636 | TCP | autoriser (accès centralisé, facultatif) |
| Appliance | Serveur SMTP, serveur syslog | 587 / 514 | TCP / UDP | autoriser (alertes, journaux, facultatif) |
| Appliance | Source des mises à jour | 443 | TCP | autoriser (mises à jour, facultatif) |
| toute source | toute destination | tout | tout | refuser |


kbmc — AGPL-3.0-or-later. Les noms de produits cités décrivent une compatibilité ; kbmc n'est affilié à aucun éditeur.
