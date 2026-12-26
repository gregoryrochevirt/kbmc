# kbmc — Ports et flux réseau

Flux de l'appliance kbmc, relevés dans le code et contrôlés par « ss -tulpn » sur l'appliance. Son pare-feu n'ouvre que l'administration et les ports d'écoute des BMC déclarées ; tout le reste entrant est refusé.

### BMC en alias IP

Appliance seule : les IP des BMC sont des alias sur la carte d'administration.

![BMC en alias IP](images/ports-alias-fr.svg)

### VLAN dédié aux BMC

BMC sur un VLAN hors bande : seconde carte ou sous-interface 802.1Q (network.oob).

![VLAN dédié aux BMC](images/ports-vlan-fr.svg)

### Avec pare-feu

Pare-feu entre la zone des outils, l'appliance et la zone des hyperviseurs : flux à autoriser.

![Avec pare-feu](images/ports-pare-feu-fr.svg)

### Services réseau

Flux sortants facultatifs, selon les réglages (Système, Accès & sécurité, Alertes, Journaux, Mises à jour, Sauvegarde de l'application).

![Services réseau](images/ports-services-fr.svg)

### Poste de développement

tools/essais/dev-serve.sh, sans alias IP : jamais dans l'OVA.

![Poste de développement](images/ports-dev-fr.svg)

_TCP ━━ · UDP ╍╍ · Autre (série, Bluetooth, local…) ┈┈ — la flèche part de qui ouvre la connexion ; pastille en tirets : optionnel._

## Flux

| Source → Destination | Port | Protocole |
|---|---|---|
| Poste d'administration → Appliance (IP d'administration) | 443 | TCP |
| Outils et opérateurs → IP dédiée de chaque BMC — web, Redfish, console virtuelle, téléversement d'image | 443 | TCP |
| Outils et opérateurs → IP dédiée de chaque BMC _(optionnel)_ — CLI SSH (racadm, SMASH CLP, CLI Lenovo), console série | 22 | TCP |
| Outils et opérateurs → IP dédiée de chaque BMC _(optionnel)_ — IPMI sur le LAN (RMCP+), Serial over LAN | 623 | UDP |
| Réseau d'administration et des BMC → Appliance et IP des BMC _(optionnel)_ | — | ICMP |
| Appliance kbmc → vCenter — API vSphere, dépôt des images sur le datastore (/folder) | 443 | TCP |
| Appliance kbmc → Hôte ESXi de la VM _(optionnel)_ — console de la VM (ticket WebMKS) | 443 | TCP |
| Appliance kbmc → Hôte ESXi de la VM _(optionnel)_ — port série réseau de la VM (SOL), déclaré par BMC (1024-65535) | sol_port | TCP |
| Appliance kbmc → Serveur d'images _(optionnel)_ | 80, 443 | TCP |
| Appliance kbmc → Serveur d'images _(optionnel)_ | 2049 | TCP |
| Appliance kbmc → Serveur d'images _(optionnel)_ — portmapper, export NFSv3 | 111 | TCP |
| Appliance kbmc → Serveur d'images _(optionnel)_ | 445 | TCP |
| Appliance kbmc → Serveur DHCP _(optionnel)_ — premier démarrage sans adresse fixe | 67 → 68 | UDP |
| Appliance kbmc → Serveurs DNS _(optionnel)_ | 53 | TCP+UDP |
| Appliance kbmc → Serveurs NTP _(optionnel)_ | 123 | UDP |
| Appliance kbmc → Keycloak (OIDC) _(optionnel)_ | 443 | TCP |
| Appliance kbmc → Contrôleurs Active Directory _(optionnel)_ | 636 | TCP |
| Appliance kbmc → Contrôleurs Active Directory _(optionnel)_ — StartTLS | 389 | TCP |
| Appliance kbmc → Serveur SMTP _(optionnel)_ — alertes par e-mail | 587, 465, 25 | TCP |
| Appliance kbmc → Serveur syslog _(optionnel)_ | 514 | TCP+UDP |
| Appliance kbmc → Serveur syslog _(optionnel)_ — syslog sur TLS | 6514 | TCP |
| Appliance kbmc → Source des mises à jour (GitHub, GitLab, HTTP) _(optionnel)_ | 443 | TCP |
| Appliance kbmc → Source des mises à jour (GitHub, GitLab, HTTP) _(optionnel)_ — serveur HTTP sans TLS (archive contrôlée par SHA256SUMS) | 80 | TCP |
| Appliance kbmc → Destination des sauvegardes (NAS) _(optionnel)_ — sauvegarde de l'application, SMB 2/3 (smbclient) | 445 | TCP |
| Appliance kbmc → Destination des sauvegardes (NAS) _(optionnel)_ — sauvegarde de l'application, NFS v3 (libnfs, sans montage) | 2049 | TCP |
| Appliance kbmc → Destination des sauvegardes (NAS) _(optionnel)_ — portmapper puis service mountd du serveur NFS (port fixé sur le serveur) | 111, mountd | TCP |
| Appliance kbmc → Destination des sauvegardes (NAS) _(optionnel)_ — sauvegarde de l'application, SFTP (port réglable) | 22 | TCP |
| Outils et opérateurs → Poste de développement _(optionnel)_ — poste de développement seulement (dev-serve.sh), jamais dans l'OVA | 8445 | TCP |
| Outils et opérateurs → Poste de développement _(optionnel)_ — HTTPS de la BMC n (KBMC_DEV_PORTS), développement seulement | 9000 + n | TCP |
| Outils et opérateurs → Poste de développement _(optionnel)_ — SSH de la BMC n, développement seulement | 9100 + n | TCP |
| Outils et opérateurs → Poste de développement _(optionnel)_ — IPMI de la BMC n, développement seulement | 9200 + n | UDP |
| Poste de développement → Serveur d'images des essais _(optionnel)_ — tools/essais/serveur-iso.py, développement seulement | 8780 | TCP |

**À savoir**

- Ports des BMC réglables par BMC (bmcs[].services) : le pare-feu de l'appliance suit sans redémarrage.
- SOL : la règle « remoteSerialPort » du pare-feu de l'hôte ESXi doit être active.

_Logos : Simple Icons (CC0). Les noms et logos cités sont des marques de leurs propriétaires respectifs, utilisés pour désigner les produits._

_Généré par tools/docs/schema-ports.py à partir de tools/docs/ports_data.py._
