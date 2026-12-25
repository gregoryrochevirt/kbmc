# kbmc — guide d'installation et d'utilisation (version 0.2.0)

kbmc fait passer des machines virtuelles pour des serveurs physiques : chaque VM liée reçoit une **BMC simulée sur
une IP dédiée** (interface web, Redfish, racadm en SSH, IPMI). Les gestes faits sur la BMC agissent réellement sur la
VM par l'API de l'hyperviseur. La version 0.2.0 simule des BMC **compatibles Dell iDRAC 8 / 9 / 10, HPE iLO 5 / 6 / 7
et Lenovo XCC / XCC2 / IMM2** sur des VM **vSphere**.

Schémas : [kbmc-schemas.html](kbmc-schemas.html) (architecture, liaisons BMC ↔ IP ↔ VM ↔ hôte, média virtuel,
console et SOL) ; ports et flux réseau : [ports.md](ports.md) et [ports.html](ports.html).

## 1. Déployer l'appliance

1. Déployer `kbmc-<version>.ova` dans vSphere (« Déployer un modèle OVF »). Matériel : 2 vCPU, 4 Go, disque de
   64 Go (système et cache des images ISO), une carte vmxnet3, EFI. Type d'invité déclaré : Debian 11 64 bits
   (matériel vmx-19, compatible ESXi 7.0 U2 et suivants).
2. Propriétés de déploiement (toutes facultatives) :

   | Propriété | Rôle |
   |---|---|
   | `kbmc.hostname` | nom d'hôte |
   | `kbmc.ip`, `kbmc.gateway`, `kbmc.dns` | adresse `a.b.c.d/préfixe` (vide : DHCP), passerelle, DNS séparés par des virgules |
   | `kbmc.admin_password` | mot de passe initial du compte `admin` (12 caractères au moins) |
   | `kbmc.config` | fichier de configuration complet, encodé en base64 |
   | `kbmc.config_url` | URL HTTP(S) d'un fichier de configuration |
   | `kbmc.passphrase` | phrase de passe de la section `secrets` chiffrée du fichier |

3. Au premier démarrage, le service `kbmc-firstboot` lit ces propriétés, applique le fichier de configuration s'il
   est fourni (après validation), écrit la configuration réseau (systemd-networkd) puis démarre le service `kbmc`.
   La console de la VM affiche l'adresse d'administration et, si aucun mot de passe n'a été fourni, un **code
   d'installation** : la page `https://<adresse>/` demande ce code pour fixer le mot de passe du compte `admin`.

L'appliance n'a pas de SSH d'administration ; le port 22 n'est servi que par les BMC simulées, sur leurs IP dédiées.
Pare-feu (nftables) : 443/tcp, 22/tcp, 623/udp et ping, plus les ports d'écoute configurés des BMC (voir section 10).

## 2. Comptes et second facteur

- Compte principal `admin` (administrateur) et comptes locaux supplémentaires de rôle `admin` ou `viewer`
  (consultation seule) : menu **Comptes**.
- Second facteur TOTP (RFC 6238, applications d'authentification courantes) : **Comptes > Activer le second
  facteur TOTP**, scanner le code QR, confirmer avec un code.
- Sessions : cookie `HttpOnly`, `Secure`, `SameSite=Strict`, jeton anti-CSRF exigé sur toute écriture, durée 8 h.
- Toute action d'administration est inscrite au journal d'audit (menu **Audit**).

## 3. Déclarer le vCenter

Menu **Hyperviseurs** : adresse, port, **empreinte SHA-256** du certificat (bouton « Lire l'empreinte », à
comparer avec celle affichée par vCenter), compte, mot de passe, **périmètre** et datastore du cache de médias.

Le périmètre est obligatoire en pratique : préfixe des noms de VM, liste d'hôtes, liste de centres de données. kbmc
refuse toute action sur une VM hors périmètre (contrôle à chaque accès, pas seulement à la création).

Privilèges vCenter requis (rôle dédié conseillé, appliqué au périmètre) :
`VirtualMachine.Interact.PowerOn`, `PowerOff`, `Reset`, `ConsoleInteract`, `DeviceConnection`, `SetCDMedia`,
`AnswerQuestion`, `CreateScreenshot` ; `VirtualMachine.Config.Settings`, `AddRemoveDevice`, `EditDevice` ;
`Datastore.FileManagement`, `Datastore.Browse`. L'écran d'enregistrement affiche les privilèges manquants.

## 4. Créer une BMC simulée (assistant)

Menu **Nouvelle BMC** :

1. **Solution BMC** : l'une des neuf solutions simulées (tableau ci-dessous), modèle de serveur, licence (les
   licences sans média virtuel ni console sont signalées, comme sur le matériel), version du micrologiciel, numéro de
   série (proposé au hasard, longueur propre à l'éditeur). Le compte administrateur par défaut, la longueur maximale
   du nom d'utilisateur et le suffixe du nom DNS suivent la solution choisie.

   | Solution | Modèles | Licences avec média virtuel | Compte par défaut | CLI SSH | Redfish |
   |---|---|---|---|---|---|
   | iDRAC 8 | PowerEdge R630, R730 | Enterprise | root / calvin | racadm | Dell OEM (2.x) |
   | iDRAC 9 | PowerEdge R650, R750, R760 | Enterprise, Datacenter | root / calvin | racadm | Dell OEM |
   | iDRAC 10 | PowerEdge R670, R770 | Enterprise, Datacenter (Core sans) | root / calvin | racadm | Dell OEM |
   | iLO 5 | ProLiant DL360/DL380 Gen10, Gen10 Plus | Advanced, Advanced Premium | Administrator / kbmc-ilo-admin | SMASH CLP (`</>hpiLO->`) | `Oem.Hpe`, URI terminées par `/` |
   | iLO 6 | ProLiant DL360/DL380 Gen11 | Advanced, Advanced Premium | Administrator / kbmc-ilo-admin | SMASH CLP | `Oem.Hpe` |
   | iLO 7 | ProLiant DL360/DL380 Gen12 | Advanced, Advanced Premium | Administrator / kbmc-ilo-admin | SMASH CLP | `Oem.Hpe` |
   | XCC | ThinkSystem SR630, SR650, SR650 V2 | Advanced, Enterprise | USERID / PASSW0RD | CLI Lenovo (`system>`) | `Oem.Lenovo` |
   | XCC2 | ThinkSystem SR630 V3, SR650 V3 | Advanced, Enterprise, Platinum | USERID / PASSW0RD | CLI Lenovo | `Oem.Lenovo` |
   | IMM2 | System x3550 M5, x3650 M5 | IMM Advanced Upgrade (clé FoD) | USERID / PASSW0RD | CLI IMM (`system>`) | réduit (Systems, Managers, Chassis, comptes) |
2. **VM de l'inventaire** : liste des VM du périmètre (hôte, alimentation, firmware, CPU, mémoire, présence d'un
   lecteur CD) ; une VM déjà liée n'est pas proposée.
3. **IP dédiée et certificat** : adresse avec préfixe (une adresse libre du réseau hors bande est proposée), nom DNS,
   passerelle ; le bouton « Vérifier » teste l'adresse (ping, table ARP, port 443). Certificat auto-signé (CN = nom
   DNS, SAN = IP) ou importé (certificat et clé PEM, la paire est vérifiée). Compte administrateur de la BMC
   (`root` par défaut, mot de passe de 1 à 20 caractères imprimables comme sur iDRAC 9) ; port série réseau pour le
   SOL (facultatif, ajouté à la VM si elle est éteinte).

À l'enregistrement, l'IP dédiée est posée en alias sur la carte hors bande (ou sur une sous-interface VLAN si
`network.oob.vlan` est renseigné), puis la BMC écoute sur 443 (web et Redfish), 22 (SSH racadm) et 623/udp (IPMI).
Toute modification (interface, API, fichier de configuration) est appliquée sans redémarrer le service.

## 5. Utiliser une BMC simulée

### Interface web

Chaque famille a son interface reproduite fonctionnellement (structure des menus, parcours et noms de champs ; visuels,
textes d'aide et code propres à kbmc). Un bandeau permanent « Simulateur kbmc » rappelle qu'il s'agit d'une
simulation, nomme la VM liée et mène à la page **À propos** de l'appliance.

| Famille | Menus | Installer un OS |
|---|---|---|
| iDRAC 8 / 9 / 10 | Dashboard, System, Storage, Configuration, Maintenance, iDRAC Settings | ci-dessous |
| iLO 5 / 6 / 7 | Information, System Information, Firmware, Remote Console & Media, Power & Thermal, iLO Dedicated Network Port, Administration, Security | **Remote Console & Media > Virtual Media** : Scripted Media URL, case *Boot on Next Reset*, **Insert Media** ; puis **Power & Thermal > Server Power** : *Momentary Press* ou *Reset* |
| XCC / XCC2 | Home, Events, Inventory, Utilization, Storage, Remote Console, Firmware Update, Server Configuration, BMC Configuration | **Remote Console > Mount Remote Media** (URL, **Mount**) ; **Server Configuration > Boot Options** : démarrage unique *CD/DVD Rom* ; **Home > Power Action** : *Restart Server Immediately* |
| IMM2 | System Status, Events, Server Management, IMM Management (menus déroulants) | **Server Management > Remote Control** : Remote Disk, URL, **Mount** ; *One-time boot* CD/DVD ; **Server Management > Power Actions** : *Restart the server immediately* |

Parcours d'installation d'un OS sur iDRAC (connexion : Username, Password, Domain « This iDRAC ») :

1. **Configuration > Virtual Media** : « Image File Path » (`http://serveur/chemin/image.iso`, `serveur:/export/image.iso`
   en NFS, `//serveur/partage/image.iso` en CIFS, domaine / utilisateur / mot de passe facultatifs) puis
   **Connect**. La page suit le téléchargement et le dépôt sur le datastore ; l'état passe à *Connected*.
2. **Configuration > BIOS Settings > One-Time Boot** : *Virtual CD/DVD/ISO*, Boot Once *Enabled*, **Apply** — ou
   menu **Boot** de la console virtuelle.
3. **Dashboard > Power Control > Power On System** (ou *Power Cycle System*).
4. **Launch Virtual Console** : écran de la VM dans le navigateur (noVNC), menus Boot, Power, Keyboard (Ctrl-Alt-Del,
   F2, F10, F11, F12, Esc), Virtual Media (« Map CD/DVD » envoie une image du poste), Screen Capture, Full Screen.

Le démarrage unique est réel : l'ordre de démarrage de la VM est réglé (CD, disque ou réseau en tête). Comme sur une
vraie BMC, il reste affiché « Once » (Redfish `BootSourceOverrideEnabled`, racadm `BootOnce Enabled`) pendant le POST
qui suit la mise sous tension, et n'est consommé qu'à la fin de ce POST simulé, **45 s après la mise sous tension** :
l'ordre persistant est alors remis sur la VM et le réglage passe à « Disabled » / « None ». Ce délai couvre la lecture
de l'ordre de démarrage par le firmware EFI de la VM, faite après son POST et non à la mise sous tension ; remis plus
tôt, la VM démarrerait sur son disque dès qu'un OS y est installé (délai réglable par la variable d'environnement
`KBMC_DELAI_DEMARRAGE_UNIQUE`, en secondes). Sur iLO, `Oem.Hpe.PostState` vaut `InPost` pendant ce délai, puis
`FinishedPost`. Un nouveau réglage fait pendant le POST est gardé pour le démarrage suivant. Un redémarrage déclenché
depuis l'invité consomme aussi le démarrage unique (surveillance de l'heure de démarrage de la VM). *BIOS Setup* fait entrer la VM dans son setup EFI.

### Redfish

```sh
curl -k -u root:MOTDEPASSE https://192.0.2.21/redfish/v1/Systems/System.Embedded.1
curl -k -u root:MOTDEPASSE -H 'Content-Type: application/json' \
  -d '{"Image":"http://serveur/debian.iso","Inserted":true,"WriteProtected":true}' \
  https://192.0.2.21/redfish/v1/Systems/System.Embedded.1/VirtualMedia/1/Actions/VirtualMedia.InsertMedia
curl -k -u root:MOTDEPASSE -X PATCH -H 'Content-Type: application/json' \
  -d '{"Boot":{"BootSourceOverrideTarget":"Cd","BootSourceOverrideEnabled":"Once"}}' \
  https://192.0.2.21/redfish/v1/Systems/System.Embedded.1
curl -k -u root:MOTDEPASSE -H 'Content-Type: application/json' -d '{"ResetType":"On"}' \
  https://192.0.2.21/redfish/v1/Systems/System.Embedded.1/Actions/ComputerSystem.Reset
```

Ressources servies : voir le README. Paramètres de requête : `$select` (propriétés, chemins `A/B` admis) et
`$expand` (`*`, `.` ou `~`, un niveau) qui développe membres et liens. Ressources OEM lues par les outils Dell :
`Oem/Dell/DellAttributes/{iDRAC,System,LifecycleController}.Embedded.1`, `Oem/Dell/DellSystem`, `DellVideo`,
`DellControllers`, `DellSensors`, `DellSoftwareInventory`, `PowerSubsystem/PowerSupplies`, `ThermalSubsystem/Fans`,
capteurs de ventilateurs et de consommation. Sessions par `POST /redfish/v1/SessionService/Sessions` (jeton
`X-Auth-Token`, 16 sessions au plus, 30 min d'inactivité). Rôles Administrator / Operator / ReadOnly appliqués.
Les attributs iDRAC (`Managers/iDRAC.Embedded.1/Attributes`, dont `ServerBoot.1.FirstBootDevice` et
`ServerBoot.1.BootOnce`) et BIOS (`Bios/Settings`, appliqués au prochain démarrage ; tâche par `POST …/Jobs` avec
`TargetSettingsURI`) agissent sur la VM : `BootMode` change le firmware de la VM (EFI / BIOS), VM éteinte.

Sur iLO, Redfish sert l'arborescence HPE (`/redfish/v1/Systems/1/`, `/redfish/v1/Managers/1/VirtualMedia/2/`
pour le CD, actions `Oem.Hpe` `HpeiLOVirtualMedia.InsertVirtualMedia` et propriété `Oem.Hpe.BootOnNextServerReset`,
journaux IML et iLO Event Log, comptes `Oem.Hpe.LoginName` / `Privileges`, LicenseService) ; les chemins ne
tiennent pas compte de la casse et iLO 5 renvoie des URI terminées par `/`. Sur XCC / XCC2 : `Managers/1/VirtualMedia/EXT1`
(InsertMedia) — les membres `RDOC1-2` et `EXT2-4` existent mais ne montent rien —, `Bios/Pending`, `Oem.Lenovo`
(FoD, DNS), action `BootToBIOSSetup`. IMM2 n'expose qu'un Redfish réduit (Systems, Managers, Chassis, comptes, journaux),
comme le matériel : le média virtuel passe par l'interface web ou la CLI.

### racadm (SSH)

```sh
ssh root@192.0.2.21                      # invite racadm>>
ssh root@192.0.2.21 racadm getsysinfo
ssh root@192.0.2.21 racadm remoteimage -c -l http://serveur/debian.iso
ssh root@192.0.2.21 racadm set iDRAC.ServerBoot.FirstBootDevice VCD-DVD
ssh root@192.0.2.21 racadm set iDRAC.ServerBoot.BootOnce Enabled
ssh root@192.0.2.21 racadm serveraction powercycle
ssh root@192.0.2.21 racadm set BIOS.ProcSettings.ProcVirtualization Disabled
ssh root@192.0.2.21 racadm jobqueue create BIOS.Setup.1-1 -r pwrcycle
```

### SMASH CLP (iLO) et CLI Lenovo (XCC, IMM2)

```sh
ssh Administrator@192.0.2.31            # invite </>hpiLO->
</>hpiLO-> vm cdrom insert http://serveur/debian.iso
</>hpiLO-> vm cdrom set boot_once
</>hpiLO-> power reset
</>hpiLO-> show /system1 enabledstate
</>hpiLO-> set /map1/oemHPE_vm1/cddr1 oemHPE_image=http://serveur/debian.iso
</>hpiLO-> vsp                           # console série de la VM (ESC ( pour revenir)

ssh USERID@192.0.2.41                   # invite system>
system> rdmount -map -t cd -l http://serveur/debian.iso      # XCC / XCC2 (IMM2 : rdmount -r -t cd -l …)
system> rdmount -maplist
system> asu set BootOrder.BootOrder "CD/DVD Rom=Hard Disk 0"
system> power cycle
system> vpd sys
system> console 1                       # console série de la VM (ESC ( pour revenir)
```

Les rôles sont appliqués (un compte en lecture seule ne peut que lire). Les sorties restent en anglais, comme sur le
matériel.

### IPMI

```sh
ipmitool -I lanplus -H 192.0.2.21 -U root -P MOTDEPASSE mc info
ipmitool -I lanplus -H 192.0.2.21 -U root -P MOTDEPASSE chassis bootdev cdrom
ipmitool -I lanplus -H 192.0.2.21 -U root -P MOTDEPASSE chassis power cycle
ipmitool -I lanplus -H 192.0.2.21 -U root -P MOTDEPASSE sol activate
```

`mc info` rend l'identifiant constructeur IANA de la famille (Dell 674, HPE 47196, Lenovo 19046) et le nom du produit.

Suites de chiffrement RMCP+ 3 et 17 (17 est la suite par défaut d'ipmitool 1.8.19). Le SOL relie la session à un
**port série réseau de la VM en mode serveur** (`tcp://:<port>` sur l'hôte ESXi). Conditions : le port renseigné dans
la BMC (`sol_port`), ajouté à la VM quand elle est éteinte, et la règle de pare-feu ESXi **remoteSerialPort**
(« VM serial port connected over network ») activée sur l'hôte ; côté invité, une console sur `ttyS0`
(`console=ttyS0,115200`).

### Outils réels vérifiés (version 0.1.0)

Gestes complets (éjection, insertion d'une image HTTP, démarrage unique sur le CD virtuel, redémarrage, puis
démarrage de l'installateur constaté sur la console) contre une BMC simulée liée à une VM vSphere portant déjà un OS :

| Outil | Version | Gestes |
|---|---|---|
| Interface web reproduite (navigateur Chromium) | — | Virtual Media > Connect, BIOS Settings > One-Time Boot, Power On, console ; installation complète de Debian 13 |
| Scripts Dell iDRAC-Redfish-Scripting (Python) | dépôt public, novembre 2026 | `GetSetPowerStateREDFISH.py`, `InsertEjectVirtualMediaREDFISH.py`, `SetNextOneTimeBootVirtualMediaDeviceOemREDFISH.py --reboot` (import SCP), `GetSystemHWInventoryREDFISH.py` |
| Ansible `community.general` | 14.1.0 (ansible-core 2.22) | `redfish_command` : `VirtualMediaEjectAll`, `SetOneTimeBoot` (Cd), `PowerForceRestart` ; `redfish_info` |
| Ansible `dellemc.openmanage` | 11.0.1 | `idrac_virtual_media` (insertion), `idrac_system_info` (inventaire complet, aucune ressource manquante) |
| racadm (SSH, OpenSSH) | — | `remoteimage -d/-c/-s`, `set iDRAC.ServerBoot.FirstBootDevice VCD-DVD`, `BootOnce Enabled`, `serveraction powercycle` |
| ipmitool | 1.8.19 | `mc info`, `chassis status`, `chassis bootdev cdrom options=efiboot`, `chassis bootparam get 5`, `chassis power cycle` |

Playbooks d'essai : `tools/essais/ansible/lecture.yml` et `installation.yml`.

### Outils réels vérifiés (version 0.2.0, appliance déployée depuis l'OVA)

Installation complète de Debian 13 (image d'installation automatique de `tools/essais/iso-debian-auto.sh`) depuis
l'interface web reproduite de chaque famille : média virtuel, démarrage unique sur le CD, mise sous tension,
installation suivie sur la console virtuelle jusqu'à l'invite de connexion du système installé.

| Solution | Interface web reproduite | Outils réels |
|---|---|---|
| iLO 6 | Remote Console & Media > Virtual Media (Boot on Next Reset), Power & Thermal > Momentary Press | iLOrest 7.5.0 : `serverinfo`, `virtualmedia 2 <url> --bootnextreset`, `bootorder`, `serverlogs --selectlog=IML`, `reboot ForceRestart` (installateur démarré) ; ipmitool `mc info`, `chassis power status` ; SMASH CLP `show /system1` |
| iLO 5 | — (VM dédiée, installation lancée par Ansible) | playbook `tools/essais/ansible/hpe.yml` en entier : `hpe.ilo` 1.0.41 `ilo_power` (GetServerPostState : PowerOff puis InPost), `ilo_boot` (GetBootSettings), `community.general.redfish_command` (VirtualMediaEject, VirtualMediaInsert, SetOneTimeBoot Cd, PowerForceRestart), `redfish_info` (démarrage forcé « Once » pendant le POST) ; Debian installée |
| XCC2 | Remote Console > Media, Server Configuration > Boot Options, Power Action | Ansible `community.general.xcc_redfish_command` (VirtualMediaEject / VirtualMediaInsert / GetResource) puis `redfish_command` (SetOneTimeBoot Cd, PowerForceRestart) : installateur démarré (`tools/essais/ansible/xcc.yml`) ; ipmitool ; CLI `vpd sys` |
| IMM2 | Server Management > Remote Control, Server Boot Order, Server Power Actions | ipmitool ; CLI `rdmount -q` |
| iDRAC 10, iDRAC 8 | Configuration > Virtual Media, BIOS Settings > One-Time Boot, Power | ipmitool ; racadm `getsysinfo` |

`hpe.ilo` 1.0.41 importe `module_utils.redfish_utils` de `community.general`, renommé dans les versions 12 et
suivantes : il faut une `community.general` 11.x en tête de `ANSIBLE_COLLECTIONS_PATH`. Ses modules concatènent les
URI sans séparateur et ne fonctionnent qu'avec les URI terminées par « / » (iLO 5).

## 6. Médias virtuels et cache

Une image est téléchargée une fois dans le cache de l'appliance (empreinte SHA-256 ; une même URL de même taille
n'est pas retéléchargée), déposée une fois par datastore dans `[datastore] kbmc-media/<sha256>.iso`, puis montée sur
le lecteur CD de la VM. Les questions vSphere (verrou du lecteur CD à l'éjection) sont répondues automatiquement.
Menu **Cache de médias** : occupation, datastores, purge (refusée si l'image est connectée).

## 7. Journal des requêtes

Chaque requête Redfish, interface web, SSH et IPMI est journalisée (date, BMC, protocole, client, requête, statut,
durée, outil reconnu par le User-Agent). Les requêtes vers une ressource ou une commande que la simulation ne sert
pas sont marquées **non implémentées** et regroupées dans une synthèse : c'est la mesure de couverture pour un outil
donné. Conservation : `options.request_log_days` (14 jours par défaut).

## 8. Fichier de configuration unique

Un seul fichier YAML ou JSON décrit toute l'appliance : `format: kbmc-config`, `version: 1`, sections `system`,
`network` (`admin`, `oob`), `admin`, `users`, `hypervisors`, `bmcs` (solution, modèle, micrologiciel, licence,
Service Tag, VM liée, IP dédiée, certificat, comptes, services, port SOL), `options`, `secrets`.

- Schéma JSON : [kbmc-config.schema.json](kbmc-config.schema.json), généré depuis le modèle de validation
  (`python3 tools/config-schema.py`) ; exemple complet : [exemples/kbmc-config-exemple.yaml](exemples/kbmc-config-exemple.yaml).
- **Secrets** (mots de passe vCenter et des comptes des BMC, clés privées des certificats, secrets TOTP) : jamais en
  clair dans le fichier. Sans phrase de passe, ils sont absents (le fichier sert alors de modèle ; l'application
  refuse un fichier qui référence une BMC ou un hyperviseur dont le secret n'est pas déjà connu). Avec une phrase de
  passe (12 caractères au moins), ils sont chiffrés dans `secrets` : scrypt (N = 2^15, r = 8, p = 1) puis
  AES-256-GCM, données associées `kbmc-config-file-1`.
- Interface : **Fichier de configuration** → Exporter (phrase facultative), Importer → **Aperçu des différences**
  (chemin, avant, après ; les listes à identifiant sont comparées par identifiant) → **Appliquer**. API :
  `POST /api/config/export`, `POST /api/config/apercu`, `POST /api/config/appliquer`, `GET /api/config/schema`.
  Chaque export et chaque application sont audités.
- Clés en double refusées, règles de cohérence (identifiants, IP, VM et ports SOL uniques ; hyperviseur déclaré ;
  IP d'administration distincte des IP dédiées).
- Contrôle hors appliance : `python3 -m kbmc check-config fichier.yaml`.

## 9. Schémas vivants

Menu **Schémas** (et tableau de bord) : architecture de l'appliance, liaisons BMC ↔ IP dédiée ↔ VM ↔ hôte (état
d'alimentation relu à l'affichage), flux du média virtuel, de la console et du SOL. Dessinés côté serveur avec les
valeurs réelles (`GET /api/schemas/<nom>.svg?langue=fr|en&theme=clair|sombre`), mêmes gabarits que la page
autonome de la documentation (`python3 tools/docs/schemas.py`).

## 10. Ports et flux réseau

Menu **Ports** : tableau de tous les flux (source → destination, port, protocole TCP / UDP / les deux, sens, service,
obligatoire ou facultatif, chiffrement, valeur par défaut et où la changer), un schéma par mode de déploiement
(appliance seule avec alias IP ; BMC sur un VLAN dédié ; pare-feu entre la zone des outils et la zone des
hyperviseurs ; trait plein = TCP, tirets = UDP), ports ouverts à l'instant par le pare-feu de l'appliance, et en annexe
des règles prêtes à copier (nftables et table générique). Version documentaire : [ports.md](ports.md) et la page
autonome `docs/ports.html`, générées par `python3 tools/docs/ports.py` depuis la même source (`kbmc/ports.py`) ;
`tests/test_ports.py` vérifie qu'elles sont à jour et que le tableau correspond au modèle de configuration et au
pare-feu de l'OVA.

Entrants, par IP dédiée de BMC : **443/TCP** (web, Redfish, console, téléversement), **22/TCP** (CLI SSH, console
série), **623/UDP** (IPMI, SOL) ; sur l'IP d'administration : **443/TCP**. Sortants : vCenter **443/TCP**, hôte
ESXi **443/TCP** (console WebMKS) et `sol_port`/TCP (SOL), serveurs d'images 80, 443, 445, 2049 (111)/TCP, DNS 53,
NTP 123/UDP. Les ports des BMC se changent par BMC (`bmcs[].services.https_port`, `ssh_port`, `ipmi_port`) : le
service kbmc met alors à jour les ensembles `ports_tcp` / `ports_udp` du pare-feu de l'appliance
(`appliance/nftables.conf`), sans redémarrage.

**Relevé interne** (carte en tête de la page, API `GET /api/ports/releve`, lecture seule) : l'appliance exécute
`ss -H -tulpn` à l'ouverture de la page (bouton **Relever** pour recommencer) et affiche chaque socket en écoute
(protocole, adresse locale, port, processus quand il appartient au service kbmc). Le relevé est comparé au tableau :
ports attendus mais absents, ports en écoute hors du tableau (les adresses de bouclage 127.0.0.0/8 et ::1 sont
exclues, elles ne sont pas joignables du réseau) ; « Conforme au tableau des ports » sinon. `tests/test_ports.py`
vérifie la lecture de la sortie de `ss` et la comparaison. Sur l'appliance, seuls les résolveurs locaux de
systemd-resolved (127.0.0.53 et 127.0.0.54, port 53) s'ajoutent aux ports du tableau ; LLMNR et mDNS sont coupés
dans l'image.

## 11. À propos

Menu **À propos** (accessible aussi sans session, depuis le lien du bandeau des BMC simulées) : nom et version de
kbmc, version et date de construction de l'OVA, auteurs (Gregory Roche et Claude Code), licence AGPL-3.0-or-later
avec son texte complet servi par l'appliance (`/licence`) et l'archive du code source de la version en service
(`/source/kbmc-<version>.tar.gz`, article 13 de l'AGPL), et la devise du projet :

> « L'intelligence artificielle est formidable, ne lui faites pas confiance. »
> kbmc a été écrit avec l'aide d'une IA : malgré tous ses talents, elle se trompe parfois, exactement comme les
> humains. Vérifiez vos sauvegardes 😊

## 12. Langues et thèmes

Toutes les interfaces web (administration de l'appliance, installation du premier compte, connexion, interface et
console virtuelle de chaque BMC simulée, page autonome des schémas) existent en **français et en anglais** et en
thème **clair et sombre** :

- à l'ouverture, la langue est celle du navigateur (français si elle commence par `fr`, anglais sinon) et le thème
  suit celui du système (`prefers-color-scheme`), appliqués avant le premier affichage (pas de flash) ;
- les sélecteurs **Thème** (*Auto* / *Clair* / *Sombre*) et **Langue** (*FR* / *EN*) de l'en-tête et des pages de
  connexion sont mémorisés dans le navigateur (`localStorage` : `kbmc-theme`, `kbmc-langue`), communs à toutes les
  interfaces servies par la même adresse ; en mode *Auto*, un changement du thème du système est suivi en direct
  (schémas de l'administration redessinés) ;
- les messages d'erreur de l'appliance sont rendus dans la langue de l'interface qui appelle (en-tête
  `X-Kbmc-Langue`, catalogue `kbmc/messages.py`).

Les réponses Redfish, racadm et IPMI restent celles de l'éditeur, en anglais, y compris quand elles relaient une erreur
interne de l'appliance (traduite en anglais). Les entrées du Lifecycle Log et du journal des événements sont aussi en
anglais. La console texte de la VM de l'appliance affiche ses messages dans les deux langues.

L'interface d'une BMC simulée est rédigée en anglais (noms de menus, de pages et de champs de la documentation
publique de chaque éditeur) ; sa traduction française, propre à kbmc, est dans `kbmc/static/commun/fr.json`
(textes communs) et `kbmc/static/<dell|ilo|xcc|imm2>/fr.json`.
`python3 tools/i18n-check.py` contrôle sans navigateur qu'aucun texte affiché n'est resté sans traduction (interface
des BMC, dictionnaire de l'administration, messages de l'appliance, libellés des schémas) ; le test
`tests/test_i18n.py` le lance.

## 13. Ce que la simulation ne fait pas (0.2.0)

- Mise à jour de micrologiciel : inventaire seulement (les versions se règlent dans la définition de la BMC).
- Configuration RAID : le contrôleur et les disques de la VM sont présentés, aucun disque virtuel n'est créé.
- Second lecteur (*Virtual Removable Disk*) : présenté, non raccordable (la VM n'a qu'un lecteur CD).
- Réinitialisation de la BMC (`racadm racreset`, `Manager.Reset`) : journalisée, le service reste disponible.
- Attributs BIOS autres que `BootMode` : mémorisés et rendus, sans effet sur la VM.
- Capteurs (températures, ventilateurs, alimentations) : valeurs fixes cohérentes avec l'état d'alimentation.
- Annuaires (AD/LDAP), SNMP, alertes, Telemetry : absents.
- iLO : console HTML5 seulement (pas de console .NET ni Java) ; *Virtual Folder* et disquette virtuelle présentés,
  non raccordables. XCC : membres `EXT2-4` et `RDOC1-2` présentés, seul `EXT1` monte une image. IMM2 : pas de
  média virtuel par Redfish (comme le matériel).

## 14. Exploitation

- Service : `kbmc.service` (compte système `kbmc`, capacités `CAP_NET_BIND_SERVICE`, `CAP_NET_ADMIN` pour les
  alias, `CAP_NET_RAW` pour ping / arping ; système en lecture seule sauf `/var/lib/kbmc`).
- Réseau, nom d'hôte, fuseau et NTP de la configuration : appliqués par `kbmc-systeme.path` / `kbmc-systeme.service`
  (root) à chaque modification.
- État : `/var/lib/kbmc` (base SQLite, clé maîtresse `master.key` qui chiffre les secrets, certificats, clés d'hôte
  SSH des BMC, cache de médias).
- Journal : `journalctl -u kbmc`. L'appliance n'ayant pas de SSH d'administration, un échec du premier démarrage ou
  un arrêt du service en erreur est affiché sur la console de la VM (`/etc/issue.d/`, unité `kbmc-echec.service`).

## 15. Poste de développement

`tools/essais/dev-serve.sh <ip>` lance le service sans alias IP : administration `https://<ip>:8445/`, chaque BMC sur
des ports décalés (HTTPS 9000+n, SSH 9100+n, IPMI 9200+n). `tools/essais/parcours-web.py` et
`tools/essais/captures-admin.py` pilotent les interfaces dans un navigateur sans affichage (Playwright) ;
`tools/essais/vm.py` crée, déploie (OVA) et supprime les VM de test (périmètre : variables `KBMC_ESSAI_HOTE`,
`KBMC_ESSAI_DATASTORE`, `KBMC_ESSAI_RESEAU`, `KBMC_ESSAI_PREFIXE` ; langue et thème du navigateur de
`parcours-web.py` : variables `KBMC_LANGUE=fr|en` et `KBMC_THEME=dark|light` ; étape `clavier` : frappes dans la
console virtuelle pour les installateurs interactifs ; la session Redfish est fermée en fin de parcours, le nombre
de sessions simultanées étant limité comme sur le matériel) ; `tools/essais/serveur-iso.py` sert en HTTP des
images ISO lues sur un datastore ; `tools/essais/appliance.py` pilote l'API d'administration d'une appliance déployée
(état, déclaration d'un vCenter avec empreinte épinglée, création ou suppression d'une BMC simulée).

`tools/essais/parcours-famille.py <ilo|xcc|imm2> URL UTILISATEUR MOT_DE_PASSE ÉTAPE` conduit le même parcours dans
les interfaces iLO, XCC et IMM2 (montage de l'image, démarrage unique sur le CD, alimentation, éjection, captures de
pages et de la console). `tools/essais/appliance.py URL bmc … [SOLUTION]` crée une BMC de n'importe quelle solution
(compte, modèle et licence avec média repris de la solution). `tools/essais/iso-debian-auto.sh` prépare une ISO
d'essai : Debian netinst officielle avec un fichier preseed, installation sans question et sans miroir (paquets du
CD), pour vérifier une installation complète par le média virtuel sans conduire l'installateur au clavier (hash du
mot de passe root fourni par la variable `KBMC_ESSAI_ROOT_HASH`, jamais écrit dans le dépôt).
