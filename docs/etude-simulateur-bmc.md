# kbmc — étude d'un simulateur de BMC (iDRAC, iLO, XCC / IMM) qui pilote des machines virtuelles

Statut : étude (2026-12-25) ; MVP livré en version 0.1.0 (voir [guide.md](guide.md) et le CHANGELOG). Nom provisoire.

## 0. Objet et périmètre

kbmc est une appliance livrée en OVA, administrée par une interface web HTTPS, qui fait passer des machines
virtuelles pour des serveurs physiques. Chaque « serveur simulé » expose une carte d'administration hors bande
(BMC) avec sa propre adresse IP, reconnue par les outils réels comme :

- Dell iDRAC 8 / iDRAC 9 / iDRAC 10 (PowerEdge R630 / R730, puis R650, R750, R760, puis génération 17 type
  R770) ;
- HPE iLO 5 / iLO 6 / iLO 7 (ProLiant DL360 / DL380 Gen10, Gen11, puis Gen12) ;
- Lenovo XCC / XCC2 (ThinkSystem SR650 V2 / V3) et IMM2 (System x).

Principe d'utilisation : dans l'interface de kbmc, on **choisit une solution BMC** (iDRAC 8/9/10, iLO 5/6/7,
XCC/XCC2, IMM2) et un modèle de serveur, on lui **attribue une VM** prise dans l'inventaire de l'hyperviseur, et on
lui donne une **IP dédiée** (alias IP sur l'interface de l'appliance, ou carte / VLAN dédié) avec son propre
certificat. Sur cette IP, la BMC simulée sert **sa propre interface web**, organisée comme celle de la BMC réelle
(mêmes menus, pages, parcours et noms de champs, visuels refaits — voir 3.5 et 4), ainsi que Redfish, IPMI et la
ligne de commande SSH de la marque.

Les gestes faits sur la BMC simulée (alimentation, démarrage, média virtuel, console, configuration du BIOS, RAID)
sont exécutés réellement sur la VM, dans l'hyperviseur : vSphere d'abord, puis Proxmox VE, KVM / libvirt, XCP-ng,
Hyper-V.

Usages visés :

- **formation** : manipuler une BMC, installer un OS par média virtuel, diagnostiquer une panne matérielle simulée ;
- **tests d'outils de déploiement** sans matériel : installation d'OS par média virtuel, playbooks Ansible,
  Ironic / Metal3, scripts Redfish, outils d'éditeurs ;
- **tests de non-régression** : la même suite d'outils réels joués contre une flotte simulée, de façon répétable.

Hors périmètre : émuler le micrologiciel d'un vrai BMC, exécuter les binaires des éditeurs, copier leur code
d'interface, leurs logos, icônes ou images.

Conventions du document : **[repris]** = idée ou mécanisme existant ailleurs ; **[nouveau]** = proposition propre
à kbmc ; **(non vérifié)** = point non confirmé par une source officielle lue pendant l'étude.

---

## 1. Existant

### 1.1 Existant interne (workspace)

#### Émulateur iDRAC du déploiement Nutanix (`deploy_nutanix/lab-bios/idrac_emu_esxi.py`)

Service Flask HTTPS sur le port 443 qui se présente comme un iDRAC (PowerEdge R640) à Nutanix Foundation, et
dont le « serveur » est une VM ESXi pilotée par pyVmomi.

- Redfish minimal : racine, sessions (jeton fixe, authentification non contrôlée), `Systems/System.Embedded.1`,
  `Managers/iDRAC.Embedded.1`, BIOS en lecture, `ComputerSystem.Reset`, média virtuel CD / RemovableDisk sous
  Systems et Managers, `DellLCService.GetRemoteServicesAPIStatus`, `ImportSystemConfiguration` (qui se contente de
  placer le CD en tête de démarrage), tâches toujours « Completed ».
- Média virtuel : l'ISO est téléchargée, déposée sur le datastore par l'accès fichier de vCenter, puis montée sur le
  lecteur CD. Insertion synchrone, car l'outil appelant rallume la VM juste après.
- Enseignements précieux, notés dans le code :
  - toute **question vSphere** (verrou du CD-ROM, etc.) **gèle la VM** : un fil y répond automatiquement ;
  - l'éjection ne démonte pas réellement le CD (le démonter alors que l'invité le verrouille déclenche cette
    question) ;
  - le fichier déposé par l'accès HTTP du datastore était créé en 0600 et illisible au démarrage : correction des
    droits par SSH sur l'ESXi ;
  - l'ordre de démarrage par `bios.bootOrder` (extraConfig) a été nécessaire sur cette VM, `bootOptions` seul ne
    suffisait pas (à requalifier selon BIOS / EFI, voir 2.4) ;
  - une route « attrape-tout » journalise chaque appel non implémenté : c'est la méthode la plus rapide pour
    découvrir ce qu'un outil réel appelle.
- Limites : une seule VM, identifiants et noms en dur dans le script, pas d'IPMI, pas de console, inventaire
  quasi vide, pas de capteurs ni de journaux.

#### Émulateur Redfish d'essais d'un autre projet du workspace (`kstore-vcenter/tools/essais/redfish_emu.py`)

Émulateur iDRAC 9 (firmware 6.x) ou iLO 5, un processus par BMC, écrit pour les essais d'un outil de déploiement
sur « serveur physique ». Étudié ici seulement comme existant : ce n'est ni une cible ni un client de kbmc.

- Authentification Basic et sessions `X-Auth-Token`, certificat auto-signé généré au démarrage.
- Alimentation complète (`On`, `ForceOff`, `ForceRestart`, `GracefulShutdown`, `GracefulRestart`,
  `PushPowerButton`) exécutée sur la VM.
- Média virtuel : téléchargement HTTP/HTTPS sans vérification du certificat (comportement d'une BMC), dépôt sur le
  datastore, montage ; l'éjection démonte et supprime l'image. Chemins iDRAC (`Managers/iDRAC.Embedded.1/
  VirtualMedia/CD` et `Systems/System.Embedded.1/VirtualMedia/1`) et iLO (`Managers/1/VirtualMedia/2`, action OEM
  `HpeiLOVirtualMedia.InsertVirtualMedia`, `Oem.Hpe.BootOnNextServerReset`).
- Démarrage unique : CD en tête puis retour au disque **45 secondes** après la mise sous tension (minuterie).
- Inventaire : disques avec un identifiant NAA dérivé de l'UUID du VMDK (vu par Linux en `/dev/disk/by-id/wwn-…`),
  cartes réseau avec les MAC réelles, modèle et numéro de série fictifs.
- Licence simulée : présente, ou absente (`--sans-licence`, « iLO Standard ») — l'outil client refuse alors de
  continuer, ce qui a validé le cas « licence absente ».
- Garde-fou : refus de toute VM hors d'un préfixe de nom de test.
- Lecture seule d'un iDRAC réel pour caler les formats : un disque SATA membre d'un volume RAID remonte un NAA égal à
  l'adresse SAS du port, et un volume n'a pas d'identifiant — un simulateur fidèle doit reproduire ces cas
  dégradés, pas seulement le cas idéal.
- Limites : une VM par processus, BMC distinguées par **port** et non par adresse IP, pas d'IPMI, pas de console,
  pas de capteurs, pas de journaux, pas de RAID, double copie de l'ISO, minuterie fragile pour le « once ».

#### Passerelle de console et banc BMC d'un autre projet du workspace (kdeploy, existant étudié)

- Rôle `deploy_baremetal` (toolkit esxi-bmc) : installation sur matériel physique par Redfish (média virtuel,
  démarrage sur CD, redémarrage) ou IPMI en repli (boot device + power cycle, sans média virtuel). Son README cite
  un banc `kcenter-bmc-lab/` (sushy-tools, VirtualBMC, mockups iDRAC / iLO) qui **n'est plus présent** dans le
  workspace.
- `kvm-console/server.py` : passerelle KVM iDRAC 6 (visionneuse Java) vers le navigateur (noVNC) avec ticket signé
  HMAC à usage unique, mot de passe VNC aléatoire par session, liste blanche de cibles. Le **modèle de sécurité**
  (ticket signé, aucune donnée sensible en paramètre d'URL) est à reprendre pour la console de kbmc.
- `probe.py` / `/api/bmc/ports` : identification d'une carte réseau en interrogeant Redfish pendant qu'on branche un
  câble — idée retenue de façon générique : état de lien simulé par carte (voir 2.7).

#### Chaîne de livraison et charte retenues

Debian 13 ; décision de mise en œuvre (0.1.0) : système construit par mmdebstrap sans root (disque GPT, GRUB EFI
autonome, VMDK streamOptimized, OVF à propriétés de déploiement), livraison en OVA d'abord, `.deb` et ISO ensuite ; aucune mise à jour automatique, mises à jour proposées depuis les releases GitHub publiques et
installées sur clic ; interface sombre style Clarity / NSX (texte ≥ 12 px, contrastes WCAG AA, pas de rouge vif,
icônes Lucide en sprite local, aucun CDN) ; licence AGPL-3.0-or-later.

### 1.2 Existant externe

| Projet | Fonction | Protocoles | Back-ends | Licence | Maintenance | Limites pour kbmc |
|---|---|---|---|---|---|---|
| **sushy-tools** (OpenStack) | Émulateur Redfish « dynamique » + serveur de mockups statiques, pour développer et tester Sushy / Ironic | Redfish | libvirt, OpenStack (Nova), Ironic, « fake » | Apache-2.0 | Projet OpenStack actif (date de dernière version non lue) | Pas de vSphere, Proxmox, Hyper-V, XCP-ng ; modèle DMTF générique, pas de personnalité Dell / HPE / Lenovo ; média virtuel ISO seulement, en UEFI ; BIOS non documenté ; « pas pour la production » |
| **VirtualBMC** (OpenStack) | BMC IPMI pour domaines libvirt | IPMI 2.0 (lanplus) | libvirt | Apache-2.0 | Actif (date non lue) | Commandes : power on/off/soft/diag/reset/status, `chassis bootdev pxe/disk/cdrom`, `bootparam get 5`, `sol activate` ; rien d'autre (pas de SEL, capteurs, FRU) |
| **vbmc4vsphere** (projet communautaire) | VirtualBMC adapté à vSphere | IPMI | vSphere | Apache-2.0 (non vérifié) | Peu actif (dernière mise à jour il y a environ 3 ans selon un miroir) | IPMI seulement, réponses factices hors alimentation |
| **DMTF Redfish Mockup Server** | Sert un mockup statique | Redfish (GET, PATCH / POST limités), HTTPS, SSDP | aucun | BSD-3-Clause | DMTF | Aucune logique : renvoie 204 sur un PATCH invalide qu'un vrai iLO refuse en 400 ; pas d'authentification |
| **DMTF Redfish Mockup Creator** | Capture l'arborescence d'un service réel en mockup | Redfish | — | BSD-3-Clause (non vérifié) | DMTF | Capture = données d'un matériel réel (à anonymiser) |
| **DMTF Redfish Interface Emulator** | Émulateur statique ou dynamique (une API Python + un modèle par ressource), interface de composition | Redfish | aucun (modèle interne) | Licence DMTF (nom non affiché sur la page lue, non vérifié) | DMTF | Code à écrire par ressource, aucun lien avec un hyperviseur |
| **DMTF Redfish Service / Protocol / Interop Validator** | Conformité au schéma, au protocole, à un profil d'interopérabilité | Redfish | — | DMTF (BSD-3-Clause, non vérifié) | DMTF | Outils de test : critères de sortie de kbmc |
| **OpenBMC / bmcweb** | Vrai micrologiciel de BMC open source (Redfish en C++) ; simulable sous QEMU | Redfish, IPMI | matériel / QEMU | Apache-2.0 | Très actif | Lié à D-Bus et au matériel ; personnalité OpenBMC, pas Dell / HPE / Lenovo |
| **KubeVirtBMC** et **KubeVirt Redfish** (OKD / OpenShift, aperçu technologique) | BMC virtuelle pour VM KubeVirt | IPMI, Redfish | KubeVirt | Apache-2.0 (non vérifié) | Actifs (2026) | Spécifiques à Kubernetes ; montre que le besoin « VM pilotées comme du bare-metal » est réel et courant |
| **Simulateurs éditeurs** | Aucun simulateur iDRAC officiel trouvé : Dell oriente vers son dépôt `iDRAC-Redfish-Scripting` (GPL-2.0) + le Mockup Server DMTF (livre blanc « Simulate an iDRAC Redfish Environment Using Redfish Mockup Server ») ; HPE publie un tutoriel « Build your own iLO Redfish simulator » (2021) qui assemble Mockup Creator + Mockup Server + iLOrest ; rien trouvé chez Lenovo | Redfish statique | — | — | — | Statique, sans état, sans effet sur une machine |

« iLO Amplifier Pack » (outil HPE de gestion de flotte d'iLO) n'est **pas** un simulateur : c'est un client.

**Ce que kbmc reprend :**

- de sushy-tools : le découpage « frontal Redfish / pilote de système », le principe d'un `Manager` par `System`,
  l'insertion de média par URL HTTP(S) puis montage sur la VM, l'idée de jeux de fonctions activables ;
- de VirtualBMC / pyghmi : la pile IPMI côté serveur (RMCP+, SOL) — à réutiliser comme bibliothèque (Apache-2.0,
  compatible AGPLv3) plutôt qu'à réécrire ;
- du Mockup Creator : la capture d'un vrai serveur comme **référence de conformité** (diff entre réponse simulée et
  réponse réelle), pas comme données livrées ;
- des validateurs DMTF : tests automatiques de chaque personnalité ;
- de l'interne : tout ce qui est listé en 1.1 (enseignements vSphere, cas dégradés, garde-fou de nom, ticket signé
  de console).

**Recommandation de base technique** : un moteur propre (Python, FastAPI / asyncio), avec un modèle de données
Redfish unique et des **personnalités** déclaratives par marque, réutilisant pyghmi pour IPMI, pyVmomi /
proxmoxer / libvirt-python / XenAPI / WinRM pour les back-ends, et les validateurs DMTF en intégration continue.
sushy-tools n'est pas pris comme socle (pas de modèle OEM, pas de multi-IP, pas de vSphere, cycle de vie lié à
Ironic) mais sert de référence et de client de test.

---

## 2. Ce qu'il faut simuler pour être reconnu par les vrais outils

### 2.1 Principe : identité, chemins, comportements

Les outils reconnaissent une BMC par trois couches, à reproduire dans l'ordre :

1. **Identité** : `ServiceRoot.Vendor` / `Product`, `Oem` de la racine (HPE : `Oem.Hpe.Manager[].ManagerType`
   « iLO 5 » utilisé par iLOrest), `Manager.Model` / `FirmwareVersion`, `System.Manufacturer` / `Model` /
   `SKU`, en-tête `Server` HTTP, identifiant fabricant IPMI (`mc info`), bannière SSH.
2. **Chemins** : identifiants des ressources figés par marque (`System.Embedded.1`, `iDRAC.Embedded.1` chez Dell ;
   `Systems/1`, `Managers/1` chez HPE et Lenovo), emplacements du média virtuel, extensions OEM.
3. **Comportements** : codes HTTP (202 + `Location` vers une tâche, 204, 400 avec `@Message.ExtendedInfo`),
   identifiants de messages, tâches asynchrones et leurs états, délais réalistes, erreurs de licence.

Chaque personnalité est un ensemble de fichiers déclaratifs (gabarits JSON + règles), versionné par marque, modèle
et version de firmware, testé contre une capture de référence quand elle existe.

### 2.2 Arborescence Redfish commune (DMTF)

Spécification Redfish DSP0266 (dernière version publiée relevée : 1.25.0, septembre 2026) et schémas DSP8010.
Repères de version par génération : iLO 7 implémente Redfish 1.20.0 ; XCC2 Redfish 1.20.0 (bundle 2023.x) ; XCC3
Redfish 1.17.0 (bundle 2024.3) selon sa documentation.

Ressources minimales :

- `ServiceRoot`, `SessionService` (sessions, `X-Auth-Token`, expiration), `AccountService` (comptes, rôles
  Administrator / Operator / ReadOnly, LDAP / Active Directory), `CertificateService` (CSR, import),
  `EventService` (abonnements, SSE, `SubmitTestEvent`), `TaskService`, `UpdateService` (`SimpleUpdate`, envoi
  multipart, `FirmwareInventory`), `LicenseService` (schéma DMTF récent), `JsonSchemas`, `Registries`.
- `Systems/{id}` : `PowerState`, `ComputerSystem.Reset` et ses `ResetType@Redfish.AllowableValues`, `Boot`
  (`BootSourceOverrideTarget` / `Enabled` Once ou Continuous / `Mode` UEFI ou Legacy, `BootOrder`,
  `BootOptions`), `Bios` + `Bios/Settings` (`@Redfish.Settings`, application au prochain redémarrage),
  `Processors`, `Memory`, `Storage` / `Drives` / `Volumes`, `EthernetInterfaces`, `SecureBoot`,
  `VirtualMedia` (chemin récent), `LogServices`, `IndicatorLED` / `LocationIndicatorActive`.
- `Managers/{id}` : modèle, firmware, `NetworkProtocol`, `EthernetInterfaces` (IP de la BMC), `VirtualMedia`
  (chemin historique), `GraphicalConsole` / `SerialConsole`, `LogServices`, `Manager.Reset` (BMC indisponible
  pendant quelques minutes).
- `Chassis/{id}` : `Thermal` / `ThermalSubsystem`, `Power` / `PowerSubsystem` (alimentations, redondance),
  `Sensors`, `NetworkAdapters`, `PCIeDevices`, `Assembly`.

### 2.3 Spécificités par marque

#### Dell iDRAC 9 / iDRAC 10

- Identifiants : `Systems/System.Embedded.1`, `Managers/iDRAC.Embedded.1`, `Chassis/System.Embedded.1`,
  disques `Disk.Bay.N:Enclosure.Internal.0-1:RAID.Integrated.1-1`, cartes `NIC.Integrated.1-1-1`, etc.
- Média virtuel : historiquement `Managers/iDRAC.Embedded.1/VirtualMedia/CD` et `RemovableDisk` ; avec les
  firmwares récents, `Systems/System.Embedded.1/VirtualMedia/1` (constaté dans l'essai interne sur firmware 6.x ;
  la version exacte de bascule n'a pas été confirmée dans la documentation Dell — non vérifié). Ironic signale que
  le démarrage par média virtuel ne fonctionne correctement qu'à partir du firmware 6.00.00.00 : les deux
  comportements (ancien et récent) sont à proposer selon la version simulée.
- Démarrage unique sur média virtuel : soit `Boot` standard, soit l'action OEM d'import SCP
  (`ShareParameters` + `ServerBoot.1#BootOnce` / `FirstBootDevice=VCD-DVD`) — c'est le chemin utilisé par de
  nombreux scripts Dell.
- OEM Dell : `Oem.Dell` dans System / Manager, `DellJobService` et `Managers/iDRAC.Embedded.1/Jobs/JID_…`
  (états `Scheduled`, `Running`, `Completed`, `Failed`, pourcentage), `ExportSystemConfiguration` /
  `ImportSystemConfiguration` / aperçu d'import (SCP en XML ou JSON), `DellLCService` (dont
  `GetRemoteServicesAPIStatus` attendu par Foundation et d'autres outils), journal Lifecycle (`LogServices/Lclog`)
  et SEL (`LogServices/Sel`), attributs iDRAC / System / Lifecycle (`Managers/…/Attributes`), registre
  d'attributs BIOS.
- Licences : iDRAC 9 Basic / Express / Enterprise / Datacenter ; iDRAC 10 Core / Enterprise / Datacenter. Le média
  virtuel et la console demandent Enterprise ou plus (documenté pour iDRAC 7 à 9 ; pour iDRAC 10, Enterprise
  ajoute le média virtuel selon le guide de licences Dell).
- RACADM : sous-ensemble à simuler en **SSH** (l'iDRAC expose `racadm` dans son shell SSH) : `getsysinfo`,
  `serveraction powerup|powerdown|powercycle|hardreset|graceshutdown`, `remoteimage -c|-d|-s`, `get` / `set` sur
  `iDRAC.*`, `BIOS.*`, `jobqueue view|create|delete`, `getsel` / `clrsel`, `lclog view`, `license view`,
  `get iDRAC.ServerBoot`. Le **RACADM distant** (`racadm -r`) utilise un protocole HTTPS propre à Dell dont la
  documentation publique n'a pas été trouvée : à étudier par observation de trafic entre l'outil et un iDRAC
  réel possédé, ou à exclure (non vérifié).
- WS-Man : déprécié par Dell, non prévu (option tardive si un outil ancien l'exige).
- Modèles : PowerEdge R630 / R730 (iDRAC 8, firmware 2.x), R650 / R750 / R760 (iDRAC 9, firmware 6.x / 7.x),
  R770 (iDRAC 10, 1.x).
- iDRAC 8 : Redfish plus réduit (apparu en firmware 2.x, version exacte non vérifiée), WS-Man et racadm très utilisés, console HTML5 ou Java ;
  à simuler surtout pour l'interface web et racadm, Redfish au niveau du firmware 2.7x.
- iDRAC 10 : compatibilité API et CLI annoncée avec iDRAC 9 par Dell ; interface web entièrement refaite
  (navigation latérale) ; même modèle de données, carte d'interface différente.

#### HPE iLO 5 / iLO 6 / iLO 7

- Identifiants : `Systems/1`, `Managers/1`, `Chassis/1`.
- Média virtuel : `Managers/1/VirtualMedia/2` (CD / DVD) et `/1` (disquette / USB), action standard
  `VirtualMedia.InsertMedia` ou OEM `HpeiLOVirtualMedia.InsertVirtualMedia`, démarrage par
  `Oem.Hpe.BootOnNextServerReset` (repris dans l'émulateur interne). L'intégration Ansible note qu'iLO 4 n'accepte
  que le paramètre `Image`.
- OEM HPE : `Oem.Hpe` (type et version de manager à la racine — utilisés par iLOrest pour choisir son
  comportement), `HpeiLOLicense` (`Oem.Hpe.License.LicenseString`), `HpeSecurityService`, journal IML
  (`LogServices/IML`) et journal iLO (`LogServices/IEL`), Smart Storage / `SmartStorageConfig` (Gen10) puis
  stockage DMTF (Gen10 Plus et plus), `HpeServerBootSettings`.
- iLO 7 (Gen12) : service Redfish entièrement conforme, l'ancienne API REST pré-Redfish est retirée ; schémas
  retirés (SCEP, fédération, `HpeiLOEmbeddedMedia`), TLS 1.0 / 1.1 retirés, état de sécurité par défaut
  `SecureStandard`, format de version « 1.12.00 Mar 28 2025 » au lieu de « 1.67 Feb 27 2025 ».
  `Oem.Hpe.Firmware.Current.*` déprécié au profit de `FirmwareVersion`.
- RIBCL (XML) : déprécié en iLO 6, encore présent pour compatibilité ; déprécié en iLO 7 avec HPQLOCFG / HPONCFG.
  À simuler en phase tardive (sous-ensemble : `GET_HOST_POWER_STATUS`, `SET_HOST_POWER`, `INSERT_VIRTUAL_MEDIA`,
  `SET_VM_STATUS`, `GET_FW_VERSION`) ; le point d'accès HTTPS utilisé par les clients (`/ribcl`) est connu par le
  code de `proliantutils`, pas par une documentation HPE lue (non vérifié).
- iLOrest : client Redfish ; il fonctionne si la racine, les `Oem.Hpe` et les schémas sont cohérents. Le tutoriel
  HPE montre qu'il met en cache l'arborescence à la connexion.
- SSH : SMASH CLP (`power on`, `power off hard`, `vm cdrom insert <url>`, `vm cdrom set boot_once`) et VSP (port
  série virtuel) — sous-ensemble.
- Licences : iLO Standard / Advanced (et éditions Advanced Premium Security) ; la console graphique complète et le
  média virtuel scripté demandent Advanced (non vérifié par version, notamment pour iLO 7).
- Modèles : ProLiant DL360 / DL380 Gen10 (iLO 5), Gen11 (iLO 6), Gen12 (iLO 7).

#### Lenovo XCC / XCC2 / XCC3 (et IMM2)

- Identifiants : `Systems/1`, `Managers/1`, `Chassis/1`.
- Média virtuel : collection `Managers/1/VirtualMedia` avec des emplacements `EXT1`…`EXT4` (montés depuis la
  console distante), `Remote1`…`Remote4` (montage par Redfish / interface) et `RDOC1` / `RDOC2` ; le nombre
  d'emplacements visibles change avec la licence. Un défaut connu côté outils : l'attribut `VirtualMedia` absent
  de `Managers/1` sur XCC2 — reproduire fidèlement ce genre d'écart est utile pour tester la robustesse des
  outils.
- OEM : `Oem.Lenovo` (détail non lu, guide REST XCC2 à exploiter) ; module Ansible dédié
  `community.general.xcc_redfish_command`.
- Licences : XCC Standard / Advanced / Enterprise ; XCC2 Standard / Platinum (Platinum = KVM distant et montage
  d'ISO / IMG par HTTP, Samba, NFS).
- OneCLI : outil hors bande s'appuyant sur Redfish et IPMI (protocoles exacts utilisés par commande : non vérifié).
- IMM2 : génération antérieure (System x), Redfish partiel, IPMI et CLI SSH ; interface web à onglets (System
  Status, Events, Service and Support, Server Management, IMM Management) ; en phase tardive.
- Modèles : ThinkSystem SR650 V2 (XCC), SR650 V3 (XCC2), génération suivante (XCC3).

### 2.4 IPMI 2.0

- RMCP+ (UDP 623), suites de chiffrement 3 et 17, comptes IPMI distincts ou alignés sur les comptes Redfish
  selon la personnalité.
- Commandes : `chassis power on|off|cycle|reset|soft|status`, `chassis bootdev pxe|disk|cdrom|bios`
  (+ `options=persistent,efiboot`), `chassis bootparam`, `chassis identify`, `mc info` (identifiant fabricant
  IANA : Dell 674, HPE 11, Lenovo 19046 — non vérifié), `mc reset`, `fru print`, `sdr list` / `sensor`,
  `sel list|clear`, `lan print`, `user list`, `sol activate|deactivate`.
- SOL relié au port série de la VM (vSphere : port série réseau ou canal nommé — la licence vSphere requise pour
  le port série réseau n'a pas été vérifiée ; Proxmox : socket série ; libvirt : pty / socket).
- Dell et HPE permettent de désactiver IPMI sur LAN : réglage à simuler (désactivé par défaut sur les générations
  récentes, non vérifié par génération).

### 2.5 Alimentation, démarrage, média virtuel

| Geste BMC | vSphere | Proxmox VE | libvirt / KVM | XCP-ng (XAPI) | Hyper-V |
|---|---|---|---|---|---|
| On / ForceOff / ForceRestart | PowerOn / PowerOff / Reset | `status/start|stop|reset` | `create` / `destroy` / `reset` | `VM.start` / `hard_shutdown` / `hard_reboot` | `Start-VM` / `Stop-VM -TurnOff` / `Restart-VM -Force` |
| GracefulShutdown | `ShutdownGuest` (VMware Tools) ou ACPI | `status/shutdown` (ACPI / agent) | `shutdown` (ACPI) | `clean_shutdown` | `Stop-VM` |
| PushPowerButton | ACPI selon état | idem | idem | idem | idem |
| Ordre de démarrage persistant | `bootOptions.bootOrder` (ou `bios.bootOrder` selon le cas, à requalifier) | `boot: order=` | `<boot order>` | `HVM_boot_params` | `Set-VMFirmware -BootOrder` (Gen 2) |
| Démarrage unique | ordre modifié puis remis à la fin du POST | idem | idem | idem | idem |
| Média virtuel | voir ci-dessous | `download-url` vers un stockage ISO ou stockage NFS servi par kbmc, puis `ide2` | URL HTTP(S) directe par le pilote curl de QEMU, ou fichier local | SR ISO (NFS / SMB) servi par kbmc, `VBD.insert` | partage SMB ou copie par WinRM, `Set-VMDvdDrive` |
| Mode UEFI / Legacy | `firmware = efi|bios` (VM éteinte) | `bios: ovmf|seabios` | chargeur OVMF | `HVM_boot_params.firmware` | génération 1 / 2 (fixée à la création) |
| Secure Boot | `bootOptions.efiSecureBootEnabled` | clés pré-enrôlées OVMF | NVRAM avec clés | `platform:secureboot` | `Set-VMFirmware -EnableSecureBoot` |

**Démarrage unique** : la minuterie de 45 s de l'essai interne est à remplacer par un événement : le changement
d'ordre est lu au POST, il peut être annulé dès que la mise sous tension est confirmée par l'hyperviseur (vSphere :
fin de la tâche PowerOn, plus une marge mesurée) — à valider sur BIOS et sur EFI.

**Média virtuel** — protocoles côté outil : HTTP, HTTPS (certificat vérifié ou non selon le réglage de la BMC
simulée), NFS, CIFS / SMB avec identifiants, plus `TransferMethod` Stream / Upload quand la personnalité le
prévoit. kbmc récupère l'image, la met en cache (empreinte SHA-256, réutilisation entre serveurs) et la présente à
l'hyperviseur :

- **vSphere, mode recommandé [nouveau]** : kbmc exporte son cache en **NFS en lecture seule**, monté une fois
  comme datastore sur les hôtes ; l'ISO est montée directement (`[kbmc-media] <empreinte>.iso`), sans copie ni
  question de droits. Inconvénient : demande le droit de monter un datastore sur les hôtes.
- **vSphere, mode de repli [repris]** : dépôt sur un datastore existant par l'accès fichier de vCenter, comme
  aujourd'hui (attention aux droits du fichier et aux questions vSphere).
- Éjection : suit l'état réel ; si l'invité verrouille le lecteur, la question vSphere est répondue
  automatiquement (enseignement de l'émulateur Nutanix) ; option « éjection logique seulement » pour les outils qui
  éjectent pendant que l'installeur lit encore le CD.
- Image disquette / USB (`RemovableDisk`, `/1` HPE) : présentée en second lecteur CD, disquette `.flp` ou disque
  USB virtuel selon l'hyperviseur — utile pour les fichiers kickstart / preseed / autounattend.

### 2.6 Console distante

- La console HTML5 de kbmc s'ouvre depuis la page du serveur simulé et par `GraphicalConsole` (Redfish) ; URL
  protégée par ticket signé à usage unique (modèle de ticket signé décrit en 1.1).
- vSphere : ticket `webmks` (`AcquireTicket`) et relais WebSocket vers l'hôte ESXi ; le client HTML WebMKS est un
  SDK VMware dont la licence de redistribution est à vérifier (non vérifié) ; repli : lien vers la console du
  vSphere Client.
- Proxmox : `vncproxy` + `vncwebsocket` (noVNC, MPL-2.0) — chemins d'API non confirmés sur l'API en ligne (page
  rendue en JavaScript), à vérifier.
- libvirt : VNC ou SPICE de la VM, noVNC.
- XCP-ng : console RFB fournie par XAPI (chemin `console` de la VM), relayée en WebSocket.
- Hyper-V : pas de console web native ; piste : VMConnect (RDP sur le port 2179 de l'hôte) via une passerelle
  RDP-web (le support de l'identifiant de VM par Guacamole n'a pas été vérifié).
- Fonctions attendues d'une console de BMC : Ctrl-Alt-Suppr, clavier virtuel, macros, boutons d'alimentation,
  montage d'ISO depuis le poste (téléversement vers le cache), capture d'écran, plein écran, partage / préemption de
  session.
- SOL / VSP / `console com2` : voir 2.4.

### 2.7 Inventaire matériel

- **Valeurs réelles issues de la VM** : nombre de vCPU (présentés en sockets / cœurs / threads), mémoire (découpée
  en barrettes DIMM plausibles par canal), disques (taille, identifiant NAA / WWN dérivé de l'UUID du disque
  virtuel, numéro de série stable), cartes réseau (**MAC réelles**, état de lien réel connecté / déconnecté),
  UUID du système = UUID BIOS de la VM (indispensable : les installeurs et Ironic s'en servent).
- **Valeurs simulées, cohérentes avec le modèle** : numéro de série / Service Tag Dell (7 caractères), numéro de
  série HPE, type-modèle + numéro Lenovo, contrôleur RAID / HBA (PERC H755 / HBA355i, HPE MR / SR, Lenovo RAID
  9xx — noms à prendre dans les catalogues publics de chaque modèle), cartes réseau nommées selon le modèle
  (emplacements intégrés / OCP / PCIe), alimentations, ventilateurs, versions de firmware de chaque composant,
  PCIe.
- Cas dégradés reproductibles (constatés sur matériel réel) : disque SATA derrière contrôleur RAID dont le NAA est
  l'adresse SAS du port, volume sans identifiant.
- Les valeurs simulées sont marquées comme telles dans l'interface de kbmc (jamais dans les réponses Redfish, pour
  ne pas trahir la simulation aux outils).

### 2.8 Capteurs, journaux, événements

- Capteurs : températures (entrée, sortie, CPU, DIMM), vitesses de ventilateurs, puissance consommée, tension, état
  des alimentations ; seuils (warning / critical) par modèle ; exposés en Redfish (`Thermal`, `Power`,
  `Sensors`), IPMI (SDR) et SNMP.
- Journaux : SEL (IPMI et Redfish), Lifecycle Dell, IML / IEL HPE, journal d'événements XCC ; identifiants de
  messages par marque (registres de messages), horodatage, effacement, export.
- Événements : abonnements Redfish (push HTTPS, SSE), traps SNMP v2c / v3, syslog distant, courriel — pour tester
  la supervision (Zabbix, OpenManage Enterprise, OneView, XClarity Administrator, serveurs syslog).

### 2.9 Licences

- État par serveur simulé : niveau de licence par marque (iDRAC Basic / Express / Enterprise / Datacenter ou
  Core / Enterprise / Datacenter, iLO Standard / Advanced, XCC Standard / Advanced / Enterprise ou Standard /
  Platinum), date d'expiration éventuelle, licence d'essai.
- Effet réel : sans la licence requise, le média virtuel, la console ou les fonctions concernées renvoient l'erreur
  de la marque et disparaissent de l'arborescence comme sur le matériel (exemple Lenovo : moins d'emplacements
  VirtualMedia).
- kbmc ne génère **jamais** de clé de licence d'éditeur : il simule un état, rien de plus.

### 2.10 Comptes, certificats, sécurité de la BMC

- Comptes locaux de la BMC (Dell : 16 emplacements ; rôles et privilèges par marque), politique de mot de passe,
  verrouillage après échecs, comptes par défaut **désactivables** (par défaut kbmc génère un mot de passe
  aléatoire par serveur ; option « usine » pour reproduire le nom d'utilisateur par défaut de chaque marque à des
  fins de formation).
- Annuaire : LDAP / Active Directory réellement interrogé (authentification réelle sur l'annuaire du lab de
  formation), groupes → rôles.
- Certificats : CSR, import d'un certificat signé, certificat appliqué **réellement** à l'écoute HTTPS de cette
  BMC ; certificat auto-signé régénérable ; expiration simulable.
- Sessions : durée, nombre maximum (erreur « too many sessions » reproduite), journal des connexions.

### 2.11 Mises à jour de firmware simulées

- Envoi d'un paquet (Dell DUP, HPE `.fwpkg`, Lenovo `.uxz` — extensions à confirmer par version) par
  `SimpleUpdate`, envoi multipart ou interface ; tâche avec progression réaliste ; redémarrage de la BMC ou de
  l'hôte quand le composant l'exige ; version mise à jour dans l'inventaire.
- Pas de vérification de signature des éditeurs (impossible sans leurs clés) : contrôle de nom et de taille, et
  catalogue de versions défini dans la personnalité.
- Option « catalogue en ligne » (catalogue Dell, SPP HPE, dépôt Lenovo) : lister les mises à jour disponibles
  pour tester les outils de conformité — à étudier (formats et conditions d'utilisation non vérifiés).

### 2.12 Configuration : SCP, BIOS, RAID

- **SCP Dell** (XML / JSON) : export de l'état complet du serveur simulé, import avec aperçu, mode « shutdown »
  graceful / forced / no reboot, tâche associée. Équivalents HPE (paramètres BIOS / iLO par Redfish, iLOrest
  `save` / `load`) et Lenovo (paramètres BIOS / XCC par Redfish et OneCLI).
- **Paramètres BIOS** : registre d'attributs par modèle (noms d'attributs réels, valeurs simulées), application au
  prochain redémarrage, tâche de configuration ; certains attributs ont un **effet réel** sur la VM (voir 5.2).
- **Contrôleur RAID virtuel** : disques physiques = disques virtuels de la VM ; création / suppression de volumes,
  initialisation, disque de secours, mode HBA / JBOD, état de reconstruction ; deux niveaux : simulé seulement
  (l'OS voit toujours les disques bruts) ou réaliste (voir 5.2).

---

## 3. L'appliance et son interface web HTTPS

### 3.1 Fonctions

- **Hyperviseurs** : déclaration de vCenter / ESXi, Proxmox VE, hôtes libvirt, pools XCP-ng, hôtes Hyper-V ;
  test de connexion, droits vérifiés (liste des privilèges vSphere requis affichée et contrôlée), périmètre
  autorisé (dossier, tag, pool, préfixe de nom) — kbmc refuse de piloter une VM hors périmètre (garde-fou de
  l'émulateur interne généralisé).
- **Serveurs simulés** — assistant en trois étapes :
  1. **solution BMC** : iDRAC 8 / 9 / 10, iLO 5 / 6 / 7, XCC / XCC2, IMM2, puis modèle de serveur compatible
     (R730, R760, DL380 Gen11, SR650 V3…), version de firmware, niveau de licence, numéro de série ;
  2. **VM associée** : choisie dans l'inventaire de l'hyperviseur déclaré (arborescence centre de données /
     cluster / dossier, filtre par périmètre autorisé), ou créée à partir d'un gabarit du modèle (vCPU, mémoire,
     disques, cartes, firmware EFI, lecteur CD, port série) ; contrôle de compatibilité (lecteur CD présent, EFI
     si le modèle l'exige, outils invités pour l'arrêt propre) ;
  3. **réseau de la BMC** : IP dédiée (alias sur l'interface hors bande de l'appliance, ou carte / VLAN dédié),
     masque, passerelle, DHCP ou statique, nom d'hôte, certificat propre (auto-signé généré, CSR, import),
     comptes, protocoles actifs (HTTPS, Redfish, IPMI, SSH, SNMP, RIBCL).
- **Interface web de la BMC** : servie sur l'IP dédiée (`https://<ip-bmc>/`), organisée comme la BMC choisie
  (3.5) ; l'interface d'administration de kbmc reste sur l'IP d'administration de l'appliance.
- **Réseau des BMC** : un réseau « hors bande » dédié, distinct de l'administration de kbmc ; plages d'adresses,
  VLAN (sous-interfaces 802.1Q sur une carte en trunk) ou alias IP sur un réseau à plat.
- **Cache de médias** : images récupérées, empreintes, taille, serveurs qui les utilisent, purge.
- **Pannes et scénarios** (3.3), **journal d'audit** de chaque requête reçue par chaque BMC (outil, méthode, chemin,
  code, durée — sans les secrets), **requêtes non implémentées** (liste dédiée, voir 5.2).
- **Vue rack** [nouveau] : façade de chaque serveur (voyant d'identification qui clignote quand un outil l'allume,
  état de santé, écran LCD Dell simulé), pour la formation.
- **Vue d'ensemble des BMC** : depuis l'administration de kbmc, liste des BMC simulées avec lien vers l'interface
  de chacune, état, VM liée, dernière requête reçue.

### 3.2 Adresse IP par BMC

- **Alias IP** (mode par défaut) : plusieurs adresses sur la carte « hors bande », une seule MAC ; aucune
  modification de la sécurité du port group vSphere.
- **Espace de noms réseau + macvlan par BMC** (option) : chaque BMC a sa MAC (adresse administrée localement), sa
  table ARP, son DHCP — plus réaliste, mais demande sur vSphere « Changements d'adresse MAC » et « Transmissions
  forgées » acceptés, ou l'apprentissage de MAC du vDS.
- Chaque BMC écoute sur sa propre adresse (443, 623/UDP, 22, 161/UDP) : nécessaire pour présenter le bon certificat
  (un client qui se connecte par IP n'envoie pas de SNI).
- Cible de capacité à valider : 100 BMC simulées par appliance de 4 vCPU / 8 Go (non mesuré).

- Sur une même IP de BMC : HTTPS 443 (interface web + Redfish + RIBCL pour iLO), SSH 22 (racadm, CLI iLO,
  CLI XCC), IPMI 623/UDP, SNMP 161/UDP, et le port de console propre à la marque si l'interface le requiert
  (relais WebSocket servi par kbmc sur 443 de préférence).
- Les outils clients (racadm distant, iLOrest, OneCLI, Ansible, ipmitool) ne tournent pas sur la BMC : ils
  s'y connectent par ces protocoles. OneCLI, par exemple, n'est pas « servi » par le XCC ; il faut servir les
  protocoles qu'il emploie (Redfish, IPMI — détail par commande non vérifié).

### 3.3 Injection de pannes

| Panne | Effet simulé | Effet réel optionnel |
|---|---|---|
| Disque en panne / panne prédictive | état du disque, LED, SEL / Lifecycle / IML, événement Redfish, trap SNMP | disque retiré à chaud de la VM (JBOD) ou volume dégradé (RAID réaliste) |
| Alimentation perdue | redondance perdue, événements | — ; perte des deux : VM coupée net |
| Ventilateur en panne | vitesse 0, températures en hausse, alerte | arrêt thermique simulé = arrêt de la VM après seuil |
| Erreur mémoire corrigible / non corrigible | compteurs, SEL, état de la DIMM | non corrigible : réinitialisation de la VM (« crash ») |
| Lien réseau coupé | état de lien de la carte | carte de la VM déconnectée |
| BMC qui ne répond plus / redémarre | refus de connexion, puis retour | — |
| Certificat expiré, licence expirée, horloge décalée | réponses de la BMC | — |

Chaque panne se déclenche à la main, à une heure donnée, ou dans un **scénario** (enchaînement minuté, voir 5.2).

### 3.4 Comptes de l'appliance, API, mises à jour, licence

- Comptes locaux avec TOTP, OIDC (Keycloak ou autre), rôles administrateur / formateur / stagiaire (un stagiaire ne
  voit que ses serveurs) ; secrets des hyperviseurs chiffrés au repos.
- API REST documentée (OpenAPI) de l'appliance — distincte des API Redfish simulées — pour piloter kbmc depuis une
  CI (créer une flotte, lancer un scénario, lire les résultats).
- Mises à jour : releases publiques, vérification sur clic, rien d'automatique.
- AGPL-3.0-or-later ; dépendances compatibles uniquement (Apache-2.0, BSD, MIT, MPL-2.0 ; le dépôt Dell de scripts
  en GPL-2.0 sert d'outil de test, pas de code repris).

### 3.5 Interface web de chaque BMC, reproduite fonctionnellement

**Objectif** : qu'une personne formée sur kbmc retrouve ses repères sur la vraie BMC, et inversement — mêmes
menus, mêmes pages, mêmes parcours (« monter une ISO puis démarrer dessus une fois », « créer un disque virtuel
RAID 1 », « importer une licence », « mettre à jour un firmware »), mêmes noms de champs et mêmes valeurs
proposées. **Ce qui est refait** : mise en page détaillée, styles, icônes, illustrations, photos de serveurs, textes
d'aide, code front (voir la frontière en 4).

**Méthode d'étude par solution** (à mener avant le développement de chaque personnalité) :

1. relever l'arborescence complète des menus et des pages dans le **guide de l'utilisateur officiel** de la
   version visée (Dell : iDRAC User's Guide par version ; HPE : iLO User Guide, chapitre « iLO navigation pane » ;
   Lenovo : XCC / XCC2 / IMM2 User's Guide, tableau des actions de l'interface) ;
2. pour chaque page : liste des champs, valeurs possibles, boutons, confirmations, messages ; le tout rattaché à la
   ressource Redfish ou à l'attribut correspondant (les interfaces des BMC récentes consomment elles-mêmes Redfish
   ou une API interne équivalente) ;
3. confronter à une BMC réelle possédée, en lecture seule, pour les parcours que le guide décrit mal ;
4. décrire le résultat en fichier déclaratif (« carte de l'interface ») : menus → pages → blocs → champs → source
   de données → action ; l'interface de la BMC simulée est générée à partir de cette carte et du thème propre à
   kbmc.

**Structure relevée dans les sources consultées** (premier niveau confirmé ; sous-pages marquées « à confirmer »
quand elles ne viennent pas d'une source lue pendant l'étude) :

| Solution | Navigation | Menus / onglets de premier niveau | Exemples de sous-pages |
|---|---|---|---|
| **iDRAC 8** (13e génération) | panneau de navigation à gauche + onglets de détail | Dashboard (santé, informations serveur, journaux, tâches rapides, Work Notes), Server (Power / Thermal, Alerts…), Virtual Console, iDRAC Settings, Hardware, Storage | iDRAC Settings › Network, Directory Services, Update (et retour arrière) ; Hardware › Memory, Network, Fans ; Storage › Dashboard, Physical Disk (Detail, Setup) ; arbre complet à confirmer dans le guide iDRAC 8 2.x |
| **iDRAC 9** (14e à 16e génération) | menu en bandeau en haut | Dashboard, System, Storage, Configuration, Maintenance, iDRAC Settings | System › Overview, Inventory ; Storage › Overview ; Configuration › Virtual Console, Virtual Media, BIOS Settings, Storage Configuration, System Settings ; Maintenance › Lifecycle Log, Job Queue, System Update, System Event Log, SupportAssist ; iDRAC Settings › Connectivity (autres sous-pages — Services, Users, Settings, Licenses — à confirmer) |
| **iDRAC 10** (17e génération) | refonte complète, menu latéral à gauche dépliable | page d'accueil avec icônes de santé par composant, résumé, journaux récents, accès console ; menus System, Storage (réduit à deux sous-menus), Job Queue… | System › onglet Environments (refroidissement, températures, ventilateurs, historique) ; Storage › Controllers, Physical Disks, Virtual Disks, Enclosures ; détail des tableaux en panneau latéral |
| **iLO 5** | arbre à gauche + onglets | Information, System Information, Firmware & OS Software, iLO Federation, Remote Console & Media, Power & Thermal, iLO Dedicated / Shared Network Port, Remote Support, Administration, Security, Management, Intelligent Provisioning (Performance et Lifecycle Management selon la version) | Information › Overview, Security Dashboard, Session List, iLO Event Log, Integrated Management Log, Active Health System Log, Diagnostics ; System Information › Health Summary, Processor, Memory, NIC, Device Inventory, Storage ; Firmware & OS Software › Firmware, Software, Maintenance Windows, iLO Repository, Installation Sets, Installation Queue ; Remote Console & Media › Launch, Virtual Media, Hot Keys, Security ; Power & Thermal › Server Power, Power Meter, Power Settings, Power Information, Fans, Temperatures ; Network › Summary, General, IPv4, IPv6, SNTP ; Security › Access Settings, iLO Service Port, Secure Shell Key, Certificate Mappings, CAC/Smartcard, SSL Certificate, Directory, Encryption, HPE SSO, Login Security Banner ; Management › SNMP Settings, AlertMail, Remote Syslog |
| **iLO 6** | arbre à gauche (structure héritée d'iLO 5) | à relever dans le guide iLO 6 (chapitre « iLO navigation pane ») | à confirmer |
| **iLO 7** | à relever dans le guide iLO 7 | — | pages « power information », « fan summary » attestées dans le guide |
| **XCC / XCC2** | panneau de navigation à gauche | Home, Events, Inventory, Utilization, Storage, Remote Console, Firmware Update, Server Configuration, BMC Configuration, Neighbor Group | Home › Health Summary / Active System Events, System Information and Settings, Quick Actions, Power / System Utilization / Temperature, Remote Console Preview ; Events › Event Log, Audit Log, Maintenance History, Alert Recipients ; Storage › Detail, RAID Setup ; Server Configuration › Adapters, Boot Options, Power Policy, Server Properties, Chassis ; BMC Configuration › Backup and Restore, License, Network, Security, User/LDAP, Call Home ; Neighbor Group › Discovery, Provisioning |
| **IMM2** | onglets en haut | System Status, Events, Service and Support, Server Management, IMM Management | Events › Event Log, Event Recipients ; Service and Support › Problems, Settings, Download Service Data ; Server Management › Server Firmware, Processors, …, Global Login Settings ; IMM Management › IMM Properties, Users, Network, Security, Restart IMM |

**Parcours à reproduire en priorité** (communs aux solutions) : connexion (et changement de mot de passe imposé
à la première connexion quand la version l'exige), tableau de bord / santé, alimentation (allumer, arrêt propre,
arrêt forcé, cycle, réinitialisation), console virtuelle HTML5 avec média virtuel attaché, média virtuel distant
(partage HTTP / HTTPS / NFS / CIFS), démarrage unique, stockage / RAID (contrôleurs, disques, création de
disque virtuel), réseau de la BMC, journaux (SEL, Lifecycle / IML / Event Log), licences (affichage, import,
absence), comptes et annuaire, certificats, mise à jour de firmware (envoi, tâche, redémarrage), paramètres BIOS
et profil de configuration (SCP Dell, sauvegarde / restauration iLO et XCC).

**Bandeau permanent** sur chaque page de chaque BMC simulée : « Simulateur kbmc — BMC simulée, compatible avec
<solution>, sans lien avec <éditeur> » + nom de la VM liée. Titre de l'onglet du navigateur et page de connexion
portent la même mention.

**Charte des interfaces simulées** : thème kbmc (sombre ou clair), une variante de couleur d'accent par solution
pour se repérer, typographie, icônes (Lucide, ISC) et illustrations propres. Aucune photo ni image de façade de
serveur des éditeurs : façades dessinées par kbmc.

**Console virtuelle** : le visualiseur HTML5 est celui de kbmc (noVNC ou relais WebMKS, voir 2.6) habillé avec
les mêmes menus fonctionnels que la console de la solution (Boot, Power, Virtual Media, Keyboard / Macros,
Performance, Chat selon la solution — liste par solution à confirmer dans les guides).

---

## 4. Questions légales

Ce chapitre résume l'état du droit tel qu'il ressort des sources citées ; ce n'est pas un avis juridique. Il
porte sur le droit de l'Union européenne et le droit français (lieu d'édition), avec la référence américaine pour
une diffusion publique sur GitHub.

### 4.1 Protocoles et API : libres d'implémentation

- Redfish (DMTF) et IPMI (spécification publique d'Intel, HPE, NEC, Dell) sont faits pour être implémentés par
  n'importe qui. Les conditions d'utilisation des fichiers de schémas DMTF et de la spécification IPMI sont à
  relire avant d'embarquer des schémas dans l'appliance (non vérifié).
- Extensions OEM (chemins, noms de propriétés, identifiants de messages, noms d'attributs BIOS / iDRAC, syntaxe
  des commandes racadm / CLI) : éléments fonctionnels d'interface. Directive 2009/24/CE, art. 1, § 2 : les idées
  et principes à la base d'un programme, y compris ceux de ses interfaces, ne sont pas protégés. CJUE, SAS
  Institute c. World Programming (C-406/10, 2 mai 2012) : ni la fonctionnalité d'un programme, ni son langage de
  programmation, ni le format de ses fichiers de données ne sont protégés au titre de la directive. États-Unis :
  Google c. Oracle (2021) admet comme usage loyal la réimplémentation de déclarations d'API.
- kbmc est écrit à partir des **documentations publiques** et d'observations de matériel possédé : ni
  décompilation de firmware, ni reprise de code (pas besoin de l'exception de décompilation de l'art. 6 de la
  directive).

### 4.2 Interfaces web : la frontière

Deux décisions fixent le cadre :

- **CJUE, Bezpečnostní softwarová asociace (C-393/09, 22 décembre 2010)** : une interface graphique n'est pas une
  forme d'expression d'un programme (pas de protection au titre de la directive logiciel), mais elle **peut être
  protégée par le droit d'auteur comme œuvre** (directive 2001/29/CE) si elle est une création intellectuelle
  propre à son auteur ; les éléments dont l'expression est **dictée par leur fonction technique** ne remplissent
  pas ce critère d'originalité.
- **États-Unis, Lotus c. Borland (1er circuit, 1995, 49 F.3d 807)** : la hiérarchie des menus et de leurs
  commandes est une « méthode de fonctionnement » non protégeable, même copiée mot pour mot (décision confirmée
  par une Cour suprême partagée à égalité en 1996 — non vérifié dans les sources lues).

S'y ajoutent, en droit français, la **concurrence déloyale et le parasitisme** (responsabilité civile,
art. 1240 du Code civil) : reprendre l'effort d'autrui ou créer un risque de confusion est fautif même sans
droit d'auteur — d'où l'importance de l'identification claire du simulateur (non vérifié : jurisprudence propre aux
interfaces non recherchée).

**Frontière retenue pour kbmc :**

| Permis (fonctionnel, nécessaire à la formation et à l'interopérabilité) | Interdit (expression protégée, marques, confusion) |
|---|---|
| Arborescence des menus et des pages, ordre des étapes d'un parcours | Code HTML / CSS / JavaScript, gabarits, polices propriétaires des interfaces des éditeurs |
| Noms des menus, des champs, des boutons et des valeurs (termes techniques courts, tels que dans la documentation) | Logos, icônes, pictogrammes, images, photos et dessins de façades de serveurs des éditeurs |
| Modèle de données et comportements (validation, messages d'erreur fonctionnels, tâches, délais) | Reproduction à l'identique de la composition visuelle (grille, couleurs, typographie, illustrations) qui ferait passer l'écran pour celui de l'éditeur |
| Identifiants techniques renvoyés aux outils (`Manufacturer`, `Model`, `ManagerType`, chaînes de version) | Textes d'aide, pages d'aide en ligne, notes et mentions légales des éditeurs recopiés |
| Mention « compatible avec iDRAC 9 / iLO 6 / XCC2 » pour désigner la destination | Nom de produit, logo ou communication présentant kbmc comme un iDRAC / iLO / XCC, ou comme une « réplique » / « imitation » |
| Documentation de kbmc décrivant les parcours en ses propres mots | Redistribution des firmwares, visionneuses de console, MIB, registres d'attributs ou de messages livrés sous copyright éditeur ; génération de clés de licence |

Mesures concrètes : bandeau « Simulateur kbmc » permanent sur chaque page et à la connexion (3.5), mention de
non-affiliation dans le pied de page, le README et la documentation, visuels tous refaits, option « libellés
neutres » pour un usage public (démonstration, salon) où la proximité avec l'éditeur n'est pas nécessaire.

### 4.3 Marques

- Dell, iDRAC, PowerEdge, Lifecycle Controller, HPE, iLO, ProLiant, Lenovo, XClarity, ThinkSystem sont des marques.
- Règlement (UE) 2017/1001, art. 14, § 1, c : le titulaire ne peut interdire l'usage de sa marque pour désigner ou
  mentionner des produits comme étant les siens, notamment pour indiquer la destination d'un produit, si cet usage
  est conforme aux usages honnêtes en matière industrielle ou commerciale.
- CJUE, Gillette (C-228/03, 17 mars 2005) : usage admis quand il est **nécessaire** pour indiquer la destination ;
  il n'est **pas honnête** s'il présente le produit comme une **imitation ou une reproduction** du produit
  marqué, ou s'il suggère un lien commercial. Les directives sur la publicité comparative (2006/114/CE, art. 4,
  g) vont dans le même sens.
- Conséquences : jamais « simulateur iDRAC » comme nom de produit ; formulation « BMC simulée compatible avec
  iDRAC 9 » ; aucune suggestion de partenariat ; libellés de menus contenant une marque (ex. « iLO Federation »,
  « Lifecycle Log ») conservés seulement à l'intérieur de la personnalité concernée, sous le bandeau.

### 4.4 Outils des éditeurs et captures

- Conditions d'utilisation de RACADM, OneCLI (binaires éditeur), iLOrest et des collections Ansible (sources
  ouvertes) : à relire pour vérifier qu'aucune ne restreint l'usage à du matériel de la marque (non vérifié).
- Captures de référence (Mockup Creator, relevés d'écran sur une BMC possédée) : usage interne pour les tests de
  conformité ; jamais publiées (numéros de série, MAC, adresses, textes des registres éditeur).

---

## 5. Idées

### 5.1 Repris

- Frontal Redfish + pilotes de système interchangeables, un Manager par System (sushy-tools).
- IPMI côté serveur avec SOL (VirtualBMC / pyghmi).
- Mockup Creator / Mockup Server pour la référence de conformité ; validateurs DMTF pour les tests.
- Insertion de média par URL puis montage sur la VM ; réponse automatique aux questions vSphere ; garde-fou de
  périmètre ; licence absente simulée ; identifiants de disques dérivés des disques virtuels (interne).
- Ticket signé à usage unique pour la console.
- Chaîne ISO / OVA Debian 13, mises à jour sur clic, charte sombre / claire, licence AGPL-3.0-or-later.

### 5.2 Nouveau

1. **Personnalités déclaratives et capturables** : une personnalité = fichiers versionnés par marque / modèle /
   firmware ; une commande de kbmc capture un vrai serveur du parc (lecture seule), l'anonymise et produit le
   rapport d'écart avec la personnalité.
2. **Journal des requêtes non implémentées** transformé en liste de travail : chaque appel inconnu d'un outil réel
   est regroupé par outil et par chemin — la compatibilité progresse à partir de ce que les outils font vraiment.
3. **Matrice de compatibilité publiée** : en CI, chaque personnalité est jouée par les outils réels (ipmitool,
   scripts Dell, dellemc.openmanage, iLOrest, community.general redfish / xcc, Ironic / Metal3, Foundation) ; le résultat est publié avec chaque version.
4. **Média virtuel sans copie** : stockage NFS (ou SR ISO, ou stockage Proxmox) servi par kbmc, monté une fois par
   l'hyperviseur ; cache dédupliqué par empreinte, partagé entre tous les serveurs simulés.
5. **Paramètres BIOS à effet réel** : mode UEFI / Legacy → firmware de la VM, Secure Boot → Secure Boot de la VM,
   virtualisation (VT-x / AMD-V) → virtualisation imbriquée exposée, TPM → vTPM si disponible, ordre de démarrage
   → ordre de la VM, désactivation d'une carte réseau intégrée → carte déconnectée.
6. **RAID réaliste** : créer un RAID 1 de deux disques présente à l'OS un seul disque de la taille du volume (les
   disques membres sont retirés de la VM et un disque de volume est ajouté), suppression = retour aux disques bruts ;
   un installeur voit ce qu'il verrait derrière un vrai contrôleur.
7. **Capteurs dérivés de la charge réelle** : température et puissance calculées à partir de l'utilisation CPU de la
   VM relevée par l'hyperviseur, avec inertie thermique ; une panne de ventilateur fait monter la courbe.
8. **Scénarios de formation** : enchaînements minutés (panne d'alimentation puis disque prédictif, etc.), mode
   formateur qui suit ce que fait le stagiaire (requêtes reçues), critères de réussite (« le disque en panne a été
   identifié par l'outil et remplacé »), remise à zéro de la flotte (état BMC + snapshot de VM).
9. **BMC « difficile »** : latences, BMC qui redémarre pendant une tâche, erreurs 503 transitoires, sessions
   saturées, certificat expiré, tâche qui échoue à 90 % — pour durcir les outils de déploiement.
10. **DHCP et découverte comme en usine** : BMC qui obtient son adresse en DHCP avec sa propre MAC, annonce SSDP,
    configuration automatique Dell par options DHCP (Auto Config / import SCP depuis un partage) — à confirmer
    dans la documentation Dell.
11. **Capture du démarrage** : captures d'écran périodiques de la VM pendant le POST et l'installation, rejouables
    comme le « boot capture / last crash screen » des BMC.

---

## 6. Architecture et phases

### 6.1 Architecture

```
  navigateur admin (HTTPS, OIDC / TOTP)        navigateur stagiaire + outils réels
            |                                  (HTTPS web + Redfish, SSH racadm / CLI, IPMI, SNMP, RIBCL)
            |                                              |  une IP dédiée par BMC simulée
  +---------v----------------------------------------------v-----------------------------------------+
  |  kbmc (OVA Debian 13)                                                                            |
  |  IP d'administration : interface kbmc + API OpenAPI   interface hors bande : alias IP / VLAN       |
  |                                                                                                  |
  |  frontaux par BMC : interface web de la solution (générée depuis sa carte d'interface + thème)  |
  |                     Redfish (FastAPI) | SSH (racadm, CLI iLO, CLI XCC) | IPMI (pyghmi)            |
  |                     SNMP (agent + traps) | RIBCL (iLO, tard) | console HTML5 (relais WebSocket)    |
  |            |                                                                                     |
  |  moteur : modèle de données unique par serveur simulé (modèle Redfish), personnalités           |
  |           (solution, modèle, firmware : chemins, OEM, carte d'interface, CLI), tâches, journaux, |
  |           capteurs, licences, comptes, certificats, pannes, scénarios                           |
  |            |                                                                                     |
  |  pilotes d'hyperviseur : vSphere (pyVmomi) | Proxmox (API) | libvirt | XCP-ng (XAPI) | Hyper-V   |
  |  services : cache de médias + export NFS / SMB, base SQLite, secrets chiffrés, journal d'audit   |
  +--------------------------------------------------------------------------------------------------+
```

- Interface web, Redfish et CLI SSH d'une même BMC lisent et écrivent **le même modèle** : un disque virtuel créé
  dans la page Stockage apparaît aussitôt en Redfish et dans `racadm storage get vdisks` ; une ISO montée par
  racadm apparaît dans la page Média virtuel. C'est ce qui rend la formation crédible.
- Un seul processus asynchrone pour toutes les BMC (une écoute par adresse et par port), état persistant par
  serveur simulé (SQLite), reprise après redémarrage de l'appliance.
- Pilote d'hyperviseur = interface étroite : inventaire des VM, alimentation, ordre de démarrage, média, console,
  inventaire matériel, disques, cartes, port série, captures d'écran, statistiques CPU.
- Personnalité = données (chemins, OEM, carte d'interface web, commandes CLI, messages) + petites règles (code
  limité aux comportements spécifiques : tâches Dell, SCP, OEM HPE).

### 6.2 Phases

**MVP — une solution : iDRAC 9 sur IP dédiée, liée à une VM vSphere**

- Administration kbmc : déclaration d'un vCenter, assistant « solution BMC → VM de l'inventaire → IP dédiée +
  certificat », cache de médias, journal des requêtes et des requêtes non implémentées, comptes locaux + TOTP,
  OVA.
- BMC simulée iDRAC 9 (R650 / R750 / R760, firmware 7.x, chemins 6.x en option) sur son IP :
  - **interface web reproduite** (Dashboard, System, Storage, Configuration, Maintenance, iDRAC Settings) pour les
    parcours : connexion, tableau de bord, alimentation, console virtuelle HTML5 avec média virtuel, média
    virtuel distant, démarrage unique, inventaire, Lifecycle Log / SEL, Job Queue, licences (présente / absente),
    utilisateurs, réseau de la BMC, certificat ; bandeau « Simulateur kbmc » ;
  - **Redfish** : racine, sessions, comptes, Systems (alimentation, démarrage unique / persistant, UEFI / Legacy),
    Managers, VirtualMedia (HTTP / HTTPS / NFS / CIFS), Chassis (capteurs statiques), tâches, import SCP minimal,
    licences, journaux ;
  - **racadm en SSH** : `getsysinfo`, `serveraction`, `remoteimage`, `get` / `set` iDRAC.* et BIOS.* (boot),
    `jobqueue view`, `getsel`, `lclog view`, `license view` ;
  - **IPMI** : alimentation, bootdev, `mc info`, SOL.
- Critères de sortie :
  1. installation complète d'OS standards par média virtuel **depuis l'interface web** de la BMC simulée (monter
     l'ISO, démarrage unique, console pour suivre l'installation) : Debian, puis Windows Server ou ESXi si l'ISO
     est disponible ;
  2. les mêmes gestes par **Redfish** et par des outils réels : racadm en SSH, `ipmitool`, Ansible
     `dellemc.openmanage` / `community.general.redfish_*`, un script du dépôt Dell iDRAC-Redfish-Scripting ;
  3. validateur de service Redfish DMTF sans erreur ; `ipmitool` power / bootdev / sol fonctionnels ;
  4. relecture des parcours de l'interface face au guide de l'utilisateur iDRAC 9 : aucun écart de menu ou de nom
     de champ sur les parcours du MVP ; aucun élément visuel d'éditeur (contrôle sur la liste de 4.2) ;
  5. dix BMC simultanées, chacune sur sa propre IP avec son certificat.
- Hors MVP : racadm distant (`racadm -r`, protocole à étudier), autres solutions, pannes.

**Phase 2 — iDRAC 8 / 10, iLO 5 / 6, XCC / XCC2, pannes**

- Personnalités iDRAC 8 (R630 / R730) et iDRAC 10 (R770, nouvelle navigation latérale), iLO 5 / iLO 6 (DL360 /
  DL380 Gen10 / Gen11) et XCC / XCC2 (SR650 V2 / V3), chacune avec son interface web reproduite, son Redfish et sa
  CLI SSH (racadm, CLI iLO / SMASH CLP, CLI XCC) ; console HTML5 vSphere (WebMKS) ; capteurs dynamiques ;
  injection de pannes v1 ; EventService, traps SNMP, syslog ; OIDC.
- Sortie : pour chaque solution, installation d'OS par média virtuel depuis l'interface web et par l'outil de
  référence (iLOrest, `community.general.redfish_command` / `xcc_redfish_command`, OneCLI) ; une panne de disque
  déclenchée apparaît dans l'interface web, le SEL, Redfish, SNMP et un serveur syslog.

**Phase 3 — autres hyperviseurs, configuration réaliste**

- Pilotes Proxmox VE et libvirt ; RAID réaliste ; BIOS à effet réel ; SCP complet, sauvegarde / restauration iLO
  et XCC ; mises à jour de firmware simulées ; scénarios de formation et vue rack ; matrice de compatibilité en CI.
- Sortie : la même installation par média virtuel réussit sur vSphere, Proxmox et libvirt pour toutes les
  solutions ; un scénario de formation se rejoue à l'identique.

**Phase 4 — iLO 7, XCC3, IMM2 et extensions**

- iLO 7 (Gen12), XCC3, IMM2 ; pilotes XCP-ng et Hyper-V ; RIBCL ; racadm distant si son protocole est
  documenté ; DHCP / découverte d'usine ; capture du démarrage ; plusieurs appliances fédérées.

---

## 7. Points non vérifiés (récapitulatif)

- Version de firmware iDRAC 9 où le média virtuel passe sous `Systems/System.Embedded.1/VirtualMedia`.
- Protocole du RACADM distant (`racadm -r`).
- Point d'accès HTTPS de RIBCL (`/ribcl`) et liste exacte des commandes encore acceptées par iLO 6 / 7.
- Niveau de licence iLO requis par fonction, surtout pour iLO 7 ; propriétés `Oem.Lenovo` détaillées.
- Protocoles utilisés par OneCLI hors bande.
- Identifiants fabricant IANA (Dell 674, HPE 11, Lenovo 19046).
- Licence vSphere nécessaire pour un port série réseau ; licence de redistribution du SDK HTML WebMKS.
- Chemins Proxmox `vncproxy` / `vncwebsocket` (le point `download-url` est attesté par les correctifs du projet).
- Console Hyper-V par passerelle web.
- Conditions d'utilisation des schémas DMTF, de la spécification IPMI et des outils éditeurs.
- Licences exactes de vbmc4vsphere, KubeVirtBMC, Redfish Interface Emulator, validateurs DMTF.
- Ordre de démarrage vSphere : `bootOptions` seul contre `bios.bootOrder`, selon BIOS / EFI.
- Capacité (100 BMC par appliance) : non mesurée.
- Interfaces web : sous-pages d'iDRAC 9 au-delà de celles citées par Dell (Services, Users, Settings, Licenses),
  arbre complet d'iDRAC 8, menus d'iDRAC 10 au-delà de ceux décrits, arbre d'iLO 6 et d'iLO 7, menus de la
  console virtuelle de chaque solution : à relever dans les guides officiels (les PDF Dell ont refusé la lecture
  automatique pendant l'étude ; la structure iLO 5 vient d'un test publié, à recouper avec le guide HPE).
- Droit : confirmation de Lotus c. Borland par la Cour suprême (1996) ; jurisprudence française sur le
  parasitisme appliqué aux interfaces logicielles.

---

## 8. Sources

DMTF
- Redfish, versions de DSP0266 : https://dmtf.org/dsp/DSP0266
- DSP0266 1.23.0 : https://www.dmtf.org/sites/default/files/standards/documents/DSP0266_1.23.0.pdf
- Schémas DSP8010 2026.1 : https://redfish.dmtf.org/schemas/v1/DSP8010_2026.1.pdf
- Registres DSP8011 2026.1 : https://redfish.dmtf.org/registries/v1/DSP8011_2026.1.pdf
- Redfish Mockup Server : https://github.com/DMTF/Redfish-Mockup-Server
- Redfish Interface Emulator : https://github.com/DMTF/Redfish-Interface-Emulator
- Redfish Interop Validator : https://github.com/DMTF/Redfish-Interop-Validator
- Guide de conformité DSP-IS0018 : https://www.dmtf.org/sites/default/files/standards/documents/DSP-IS0018_1.0.0.pdf

OpenStack et projets libres
- sushy-tools, émulateur dynamique : https://docs.openstack.org/sushy-tools/latest/user/dynamic-emulator.html
- sushy-tools (dépôt, Apache-2.0) : https://github.com/openstack/sushy-tools
- VirtualBMC (dépôt, Apache-2.0, commandes, SOL) : https://github.com/openstack/virtualbmc
- VirtualBMC, documentation : https://docs.openstack.org/virtualbmc/latest/
- Ironic, profil d'interopérabilité Redfish : https://docs.openstack.org/ironic/latest/admin/drivers/redfish/interop.html
- Ironic, correctif média virtuel iDRAC ≥ 6.00.00.00 : https://opendev.org/openstack/ironic/raw/commit/4a147edd4d0923f12d8ad0f111a0b9b75300d65b/releasenotes/notes/fix-redfish-vm-boot-idrac-37ec734e6643cbac.yaml
- vbmc4vsphere : https://pypi.org/project/vbmc4vsphere et https://github.com/kurokobo/virtualbmc-for-vsphere/wiki/Use-with-Nested-ESXi-and-vCenter-Server
- KubeVirtBMC / Metal3 : https://www.cncf.io/blog/2026/09/02/metal3-meets-kubevirtbmc-provisioning-kubevirt-vms-like-bare-metal/
- KubeVirt Redfish (OKD) : https://docs.okd.io/4.22/virt/post_installation_configuration/virt-kubevirt-redfish.html
- Proxmox VE, ajout de `download-url` : https://lists.proxmox.com/pipermail/pve-devel/2021-June/048980.html
- proliantutils (client RIBCL, source non officielle HPE) : https://sources.debian.org/src/python-proliantutils/2.16.3-2/proliantutils/ilo/ribcl.py

Dell
- iDRAC-Redfish-Scripting (GPL-2.0, simulation par Mockup Server) : https://github.com/dell/iDRAC-Redfish-Scripting
- Absence de simulateur officiel (forum Dell) : https://www.dell.com/community/en/conversations/rack-servers/r740-idrac9-simulation-software/647f9ee5f4ccf8a8de39640b
- Média virtuel iDRAC 6 à 9 (licence Enterprise) : https://www.dell.com/support/kbdoc/en-us/000124001/using-the-virtual-media-function-on-idrac-6-7-8-and-9
- Chemin Managers/…/VirtualMedia/CD (KB 000195913) : https://www.dell.com/support/kbdoc/ar-qa/000195913/remotefileshare-connect-failure-ipv6-over-nondefault-ports-ehtml5?lang=it
- Notes de version iDRAC 9 5.x (fonctions dépréciées) : https://dl.dell.com/topicspdf/idrac9-lifecycle-controller-v5x-series_release-notes1_en-us.pdf
- Guide de l'utilisateur iDRAC 10 1.30.xx : https://www.dell.com/support/manuals/en-in/idrac10-lifecycle-controller-v3-xx-series/idrac10_1.30.xx_ug/Revision-history?
- Présentation iDRAC 10 : https://www.dell.com/en-us/infohub/articles/introducing-idrac10-discover-what-s-new
- Guide de licences OpenManage (iDRAC 10 Core / Enterprise / Datacenter) : https://www.delltechnologies.com/asset/en-my/products/unified-workspace/briefs-summaries/openmanage-licensing-guide.pdf
- Module `idrac_virtual_media` : https://docs.ansible.com/projects/ansible/latest/collections/dellemc/openmanage/idrac_virtual_media_module.html
- Module `idrac_os_deployment` : https://docs.ansible.com/projects/ansible/latest/collections/dellemc/openmanage/idrac_os_deployment_module.html

HPE
- iLO 7, adaptation depuis iLO 6 : https://servermanagementportal.ext.hpe.com/docs/redfishservices/ilos/ilo7/ilo7_adaptation
- iLO 7, documentation Redfish : https://servermanagementportal.ext.hpe.com/docs/redfishservices/ilos/ilo7
- iLO 7, changelog : https://servermanagementportal.ext.hpe.com/docs/redfishservices/ilos/ilo7/ilo7_changelog
- iLO 6, adaptation depuis iLO 5 : https://servermanagementportal.ext.hpe.com/docs/redfishservices/ilos/ilo6/ilo6_adaptation
- Fonctions dépréciées iLO (RIBCL) : https://www.hpe.com/us/en/collaterals/collateral.c04154343.html
- Guide de scripts iLO 4 (RIBCL, SMASH CLP, IPMI) : https://support.hpe.com/hpesc/public/api/document/c03334058
- iLOrest : https://servermanagementportal.ext.hpe.com/docs/redfishclients/ilorest-userguide
- « Build your own iLO Redfish simulator » (2021) : https://developer.hpe.com/blog/build-your-own-ilo-redfish-simulator
- Correctif Ansible VirtualMediaInsert iLO 4 : https://git.lsit.ucsb.edu/ansible-collections/community.general/raw/commit/00abaf6f8025b64437e64081aa5e98021a6d2867/changelogs/fragments/4595-fix-VirtualMediaInsert-iLO4.yml

Lenovo
- Guide REST XCC2 : https://pubs.lenovo.com/xcc2-restapi/xcc_restapi_book.pdf
- Guide REST XCC : https://pubs.lenovo.com/xcc-restapi/xcc_restapi_book.pdf
- Guide REST XCC3 : https://pubs.lenovo.com/xcc3-restapi/xcc3_restapi_book.pdf
- XCC2 (niveaux Standard / Platinum, Redfish 1.20.0) : https://lenovopress.lenovo.com/lp1800-lenovo-xclarity-controller-2-xcc2
- XCC3 : https://lenovopress.lenovo.com/lp2273-lenovo-xclarity-controller-3-xcc3
- Emplacements VirtualMedia (Red Hat) : https://access.redhat.com/articles/6958685
- Défaut VirtualMedia XCC2 (OpenShift) : https://issues.redhat.com/browse/OCPBUGS-30171
- Module `xcc_redfish_command` : https://docs.ansible.com/projects/ansible/latest/collections/community/general/xcc_redfish_command_module.html

VMware / Broadcom
- `VirtualMachineTicket` (ticket webmks) : https://developer.broadcom.com/xapis/vsphere-web-services-api/7.0/vim.VirtualMachine.Ticket.html
- Tickets de console (API vSphere Automation 8.0.3) : https://developer.broadcom.com/xapis/vsphere-automation-api/8.0.3/vcenter/vm/console-tickets/

IPMI
- Spécification IPMI v2.0 rév. 1.1 (Intel) : https://www.intel.com/content/www/us/en/products/docs/servers/ipmi/ipmi-second-gen-interface-spec-v2-rev1-1.html (non consultée pendant l'étude)

Interfaces web des BMC
- Dell, fonctions de base de l'interface iDRAC (onglets System, Storage, Configuration, Maintenance, iDRAC Settings) : https://www.dell.com/support/kbdoc/en-ie/000185545/basic-idrac-ui-features
- Dell, guide de support iDRAC 9 (Lifecycle Log, System Update, System Event Log, SupportAssist) : https://www.dell.com/support/kbdoc/en-us/000178016
- Dell, guides de l'utilisateur iDRAC 9 (exemple 3.4x) : https://dl.dell.com/topicspdf/idrac9-lifecycle-controller-v34-series_Users-Guide_en-us.pdf (non lisible automatiquement pendant l'étude)
- Dell, guide de l'utilisateur iDRAC 8 2.05.05.05 : https://www.dell.com/support/manuals/en-us/idrac8-with-lc-v2.05.05.05/idrac8_2.05.05.05_ug/overview
- ServeTheHome, présentation de l'interface iDRAC 8 Enterprise : https://www.servethehome.com/dell-idrac-8-enterprise-overview/
- ITPro, test d'iDRAC 10 (navigation latérale, onglet Environments, stockage) : https://www.itpro.com/infrastructure/servers-and-storage/dell-idrac10-review-the-best-remote-server-management-solution-just-got-even-better
- StorageReview, test d'iLO 5 (arbre de navigation) : https://www.storagereview.com/hpe_ilo_5_review
- HPE, guide de l'utilisateur iLO 6 (chapitre « iLO navigation pane », copie OEM Hitachi) : https://www.hitachi.co.jp/products/it/ha8000v/download/manuals/hard/Gen11/iLO/30-7A345B12-031.pdf (non lu en détail)
- HPE, guide de l'utilisateur iLO 7 (copie OEM Hitachi) : https://www.hitachi.co.jp/products/it/ha8000v/download/manuals/hard/Gen12/iLO/30-842B82CC-012.pdf (non lu en détail)
- Lenovo, XCC2, description des actions de l'interface web : https://pubs.lenovo.com/xcc2/dw1lm_r_immactiondescriptions
- Lenovo, IMM2, description des actions de l'interface web : https://pubs.lenovo.com/imm2/dw1lm_r_immactiondescriptions
- Lenovo, guide de l'utilisateur XCC2 : https://pubs.lenovo.com/xcc2/xcc_book.pdf

Droit
- CJUE, Bezpečnostní softwarová asociace, C-393/09 (interface graphique) : https://www.fieldfisher.com/en/insights/graphical-user-interfaces-can-be-protected-by-copyright-rules-european-court (commentaire ; texte de l'arrêt sur curia.europa.eu)
- Lotus Development c. Borland International, 49 F.3d 807 (1er circuit, 1995) : https://law.resource.org/pub/us/case/reporter/F3/049/49.F3d.807.93-2214.html
- CJUE, Gillette, C-228/03 (usage de la marque pour indiquer la destination) : https://cms.law/en/gbr/legal-updates/use-of-third-party-trade-marks-permissible-provided-use-is-honest (commentaire)
- CJUE, SAS Institute c. World Programming, C-406/10 : https://www.wipo.int/wipolex/en/judgments/details/1728
- Règlement (UE) 2017/1001 sur la marque de l'Union européenne : https://eur-lex.europa.eu/eli/reg/2017/1001/oj (non consulté pendant l'étude)
- Google LLC c. Oracle America, Inc., 593 U.S. (2021) : https://www.supremecourt.gov/opinions/20pdf/18-956_d18f.pdf (non consulté pendant l'étude)
