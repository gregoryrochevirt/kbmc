# kbmc — guide d'installation et d'utilisation (version 0.4.1)

kbmc fait passer des machines virtuelles pour des serveurs physiques : chaque VM liée reçoit une **BMC simulée sur
une IP dédiée** (interface web, Redfish, racadm en SSH, IPMI). Les gestes faits sur la BMC agissent réellement sur la
VM par l'API de l'hyperviseur. La version 0.3.0 simule des BMC **compatibles Dell iDRAC 8 / 9 / 10, HPE iLO 5 / 6 / 7
et Lenovo XCC / XCC2 / IMM2** sur des VM **vSphere**.

Schémas : [kbmc-schemas.html](kbmc-schemas.html) (architecture, liaisons BMC ↔ IP ↔ VM ↔ hôte, média virtuel,
console et SOL) ; ports et flux réseau : [ports.md](ports.md) et [ports.html](ports.html).

## 1. Déployer l'appliance

1. Déployer `kbmc-<version>.ova` dans vSphere (« Déployer un modèle OVF »). Matériel : 2 vCPU, 4 Go, disque de
   64 Go (système et cache des images ISO), une carte vmxnet3, EFI. Type d'invité déclaré : Debian 11 64 bits
   (matériel vmx-19, compatible ESXi 7.0 U2 et suivants).
2. Propriétés de déploiement (toutes facultatives), rangées par catégorie, libellés en français et en anglais selon
   la langue du client vSphere :

   | Catégorie | Propriété | Rôle |
   |---|---|---|
   | Système | `kbmc.hostname` | nom d'hôte (FQDN conseillé), repris dans le certificat d'administration |
   | Système | `kbmc.ntp` | serveurs NTP séparés par des virgules (vide : ceux du DHCP, sinon ceux de Debian) |
   | Réseau | `kbmc.ip`, `kbmc.gateway` | adresse `a.b.c.d/préfixe` (vide : DHCP), passerelle |
   | Réseau | `kbmc.dns`, `kbmc.domain` | DNS séparés par des virgules, domaine de recherche |
   | Compte administrateur | `kbmc.admin_user` | identifiant du compte administrateur (défaut `kbmc-admin` ; minuscules, 3 à 32 caractères, lettre en tête, puis lettres, chiffres, « _ » ou « - ») |
   | Compte administrateur | `kbmc.admin_password` | mot de passe administrateur (12 caractères minimum) ; vide : code d'enrôlement sur la console |
   | Compte administrateur | `kbmc.admin_totp` | case « Activer la double authentification (TOTP) », **décochée par défaut** |
   | Fichier de configuration | `kbmc.config` | fichier de configuration complet, encodé en base64 |
   | Fichier de configuration | `kbmc.config_url` | URL HTTP(S) d'un fichier de configuration |
   | Fichier de configuration | `kbmc.passphrase` | phrase de passe de la section `secrets` chiffrée du fichier |

3. Au premier démarrage, le service `kbmc-firstboot` lit ces propriétés, applique le fichier de configuration s'il
   est fourni (après validation), puis les propriétés Système, Réseau et Compte administrateur (non vides, elles
   l'emportent sur le fichier), écrit la configuration réseau (systemd-networkd) et démarre le service `kbmc`. Une
   valeur refusée (identifiant mal formé, mot de passe de moins de 12 caractères) est signalée sur la console de la VM.
4. La console de la VM affiche une bannière en français et en anglais : version, adresse
   `https://<adresse>/`, empreinte SHA-256 du certificat d'administration, compte administrateur, code d'enrôlement
   (tant qu'aucun compte n'existe) et procédure de mot de passe oublié.

L'appliance n'a pas de SSH d'administration ; le port 22 n'est servi que par les BMC simulées, sur leurs IP dédiées.
Pare-feu (nftables) : 443/tcp, 22/tcp, 623/udp et ping, plus les ports d'écoute configurés des BMC (voir section 10).

## 2. Premier accès, comptes et double authentification

### Mot de passe fourni dans l'OVF

1. Ouvrir `https://<adresse>/` : identifiant (prérempli) et mot de passe de l'OVF.
2. Si `kbmc.admin_totp` est cochée : écran **« Activer la double authentification »** : QR code à scanner avec une
   application d'authentification (RFC 6238), secret en texte sous le QR code (groupes de 4 caractères) et URI
   `otpauth://` repliée, puis code à 6 chiffres affiché par l'application et **Activer**. Les connexions suivantes
   demandent ce code.
3. Le mot de passe de l'OVF reste lisible dans les options vApp de la VM : l'écran **« Changer de mot de passe »**
   est proposé (bouton **Plus tard** pour le passer). L'appliance n'en garde qu'une empreinte scrypt. Modifier la
   propriété dans vCenter après le premier démarrage ne change plus rien : la réinitialisation passe par la console.

### Mot de passe vide dans l'OVF

1. La console affiche un **code d'enrôlement** `XXXX-XXXX-XXXX-XXXX`.
2. `https://<adresse>/` : saisir ce code, puis l'identifiant (prérempli avec `kbmc.admin_user`), le mot de passe et sa
   confirmation. La case **« Activer la double authentification (TOTP) »** est cochée d'office, avec le QR code sous
   les yeux ; décochée, le compte se connecte par identifiant et mot de passe.
3. Le code est effacé à la création du compte et retiré de la bannière ; la session s'ouvre aussitôt.

### Assistant « Premier démarrage »

Carte centrée avec la frise des étapes à gauche, dans l'ordre commun aux applis du projet : **Code d'enrôlement**
(mot de passe vide seulement), **Restaurer une sauvegarde** (facultatif, voir § 8 bis : bouton sous le code
d'enrôlement, ou première étape après la connexion avec le mot de passe de l'OVF), **Compte administrateur**, **Double authentification**, **Machine** (nom d'hôte,
fuseau horaire, serveurs NTP préremplis depuis l'OVF : **Enregistrer** ou **Garder ces valeurs**), **Accès
centralisé** (Keycloak et Active Directory, facultatif : **Passer**), **Sauvegarde planifiée** (proposée : quotidienne
à 02:00 vers un NAS SMB, NFS ou SFTP, 14 fichiers gardés ; facultatif : **Passer**), **Terminé** (adresse, compte, double
authentification oui / non, procédure de secours, liens **Ports** et **Accès & sécurité**). Avec un mot de passe
dans l'OVF, les étapes Machine, Accès centralisé et Terminé suivent la première connexion. L'assistant ne s'affiche
qu'après la création du compte administrateur (déploiement ou enrôlement), jusqu'à **Terminé** ; une mise à jour
d'une appliance déjà enrôlée ne le fait pas réapparaître. API commune :
`GET /api/v1/setup/status`, `POST /api/v1/setup/start` `{code}`, `POST /api/v1/setup/account`
`{session, username, password, totp}`, `POST /api/v1/setup/totp` `{session, code}`, `PUT /api/v1/setup/machine`,
`PUT /api/v1/setup/access`, `POST /api/v1/setup/finish` ; restauration : `POST /api/v1/setup/restore/upload`,
`POST /api/v1/setup/restore/remote`, `POST /api/v1/setup/restore` (§ 8 bis).

### Comptes et sessions

- Rôles communs : **Lecture** (`reader` : tableaux, journaux, schémas, Système et Mises à jour en lecture),
  **Opérateur** (`operator` : en plus, créer, modifier et supprimer les BMC simulées, purger le cache de médias),
  **Administrateur** (`admin` : tout, dont hyperviseurs, Accès & sécurité, Configuration, Alertes, Journaux) ;
  chaque niveau inclut le précédent. Le rôle `viewer` des versions 0.1 et 0.2 est lu comme `reader`.
- Compte principal (administrateur, `kbmc-admin` par défaut) et comptes locaux supplémentaires : **Accès &
  sécurité > Comptes locaux** (identifiant, rôle, TOTP, dernière connexion ; Ajouter, Réinitialiser le TOTP,
  Supprimer). Les comptes locaux restent toujours actifs : accès de secours.
- Double authentification jamais imposée d'office : menu utilisateur **Mon compte > Activer la double
  authentification** (même écran du QR code), désactivation en saisissant un code valide.
- 5 échecs de connexion en 5 minutes depuis une adresse : refus temporaire (HTTP 429).
- Sessions : cookie `HttpOnly`, `Secure`, `SameSite=Strict`, jeton anti-CSRF exigé sur toute écriture, durée 8 h.
- Actions destructives (redémarrer, éteindre, installer une mise à jour) : mot de passe ou code TOTP redemandé
  (réponse HTTP 401 `{"key": "auth.reauth"}`).
- Menu utilisateur (en haut à droite) : **Mon compte**, **Langue**, **Thème**, **À propos**, **Déconnexion**.

### Keycloak (OIDC), Active Directory (LDAPS) et jetons d'API

Menu **Accès & sécurité** : carte **Méthodes d'accès** (interrupteurs Keycloak et Active Directory ; comptes locaux
toujours actifs), puis :

- **Keycloak (OIDC)** : émetteur (`https://<keycloak>/realms/<realm>`), client (`kbmc`), secret du client (jamais
  relu : champ « inchangé »), claims des groupes (`groups`) et de l'identifiant (`preferred_username`), adresse
  publique facultative, groupes → rôles (défauts `dl-kbmc-fc` administrateur, `dl-kbmc-rw` opérateur, `dl-kbmc-ro`
  lecture). Client Keycloak confidentiel, flux standard, adresse de retour `https://<adresse>/auth/callback`, mapper
  « Group Membership » vers le claim `groups`. Flux « authorization code » + PKCE (S256), `id_token` vérifié
  (signature JWKS, audience, émetteur) ; bouton **Se connecter avec Keycloak** sur l'écran de connexion ; à la
  déconnexion, retour par la déconnexion Keycloak. **Tester** lit la découverte OIDC.
- **Active Directory (LDAPS)** : serveurs `ldaps://dc01.exemple.lan:636` (plusieurs, pool), base de recherche,
  compte de liaison et son mot de passe (jamais relu), certificat de l'autorité PEM, vérification du certificat,
  StartTLS, attribut de l'identifiant, groupes → rôles (groupes imbriqués résolus par
  `LDAP_MATCHING_RULE_IN_CHAIN`). Connexion avec `identifiant`, `DOMAINE\identifiant` ou l'UPN ; un compte local
  du même nom est prioritaire. **Tester** lie le compte de liaison, puis l'identifiant d'essai s'il est donné
  (groupes et rôle obtenus).
- **Jetons d'API** : nom, rôle, validité (jours, facultative) ; valeur `kbmc_…` affichée une seule fois, seule son
  empreinte SHA-256 est gardée ; usage `Authorization: Bearer kbmc_…` (pas de jeton anti-CSRF) ; Révoquer.
- **Accès SSH de maintenance** : sans objet, l'appliance n'a pas de serveur SSH de maintenance (console de la VM,
  compte `kbmc-ops`) ; les ports 22 ouverts sont ceux des BMC simulées.

Secrets (secret du client Keycloak, mot de passe de liaison AD, mot de passe SMTP, jeton GitLab des mises à jour) :
chiffrés dans la base comme les autres secrets, exportés seulement avec une phrase de passe. Les interfaces
iDRAC / iLO / XCC simulées gardent leurs propres comptes : ces méthodes ne concernent que l'administration de
l'appliance.

### Compte console et mot de passe oublié

Le compte console **`kbmc-ops`** prend le mot de passe du compte administrateur : celui de l'OVF au premier
démarrage, celui choisi à l'enrôlement, puis chaque nouveau mot de passe du compte principal. Il n'a le droit `sudo`
que sur `/usr/sbin/kbmc-ctl` ; root reste verrouillé et l'appliance n'a pas de serveur SSH. Tant qu'aucun mot de
passe n'a été donné (OVF vide, enrôlement pas encore fait), `kbmc-ops` reste verrouillé.

Procédure de secours :

1. Ouvrir la console de la VM, se connecter avec le compte console `kbmc-ops`.
2. `sudo kbmc-ctl reset-admin` : supprime le mot de passe et le secret TOTP du compte administrateur, ferme les
   sessions ouvertes, écrit un nouveau code d'enrôlement, réécrit la bannière et affiche le code ; entrée d'audit
   `admin.reset` (acteur `console`).
3. Ouvrir `https://<adresse>/` et reprendre « Mot de passe vide dans l'OVF ».

Le service `kbmc` est arrêté pendant la réinitialisation puis relancé : les BMC simulées sont indisponibles quelques
secondes. Autres commandes : `sudo kbmc-ctl enroll-code [--new]` (affiche ou renouvelle le code tant qu'aucun compte
n'existe), `kbmc-ctl version`.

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
- Interface : **Configuration** → Exporter (phrase facultative), Importer → **Aperçu des différences**
  (chemin, avant, après ; les listes à identifiant sont comparées par identifiant) → **Appliquer** ; **Révisions** :
  chaque enregistrement de la configuration (date, auteur, action) est gardé (200 dernières) et se télécharge en
  YAML sans secrets. API : `POST /api/v1/config/export`, `GET /api/v1/config/export` (sans secrets),
  `POST /api/v1/config/preview`, `POST /api/v1/config/apply`, `GET /api/v1/config/revisions[/<id>]`,
  `GET /api/v1/config/schema`. Chaque export et chaque application sont audités.
- Sections `access` (Keycloak, Active Directory), `alerts`, `syslog` et `updates` depuis la 0.3.0.
- Clés en double refusées, règles de cohérence (identifiants, IP, VM et ports SOL uniques ; hyperviseur déclaré ;
  IP d'administration distincte des IP dédiées).
- Contrôle hors appliance : `python3 -m kbmc check-config fichier.yaml`.

## 8 bis. Sauvegarde de l'application (≠ fichier de configuration)

**Administration › Sauvegarde de l'application** (rôle administrateur). Deux fichiers distincts :

| | Fichier de configuration (`kbmc-config`, § 8) | Sauvegarde de l'application (`.kbak`) |
|---|---|---|
| But | décrire / reproduire une installation | remettre l'appliance **exactement** dans son état |
| Contenu | réglages choisis, secrets facultatifs | tout l'état : base complète, clé maîtresse, certificats, clés SSH, comptes, jetons, journaux, audit |

**Contenu de la sauvegarde** : base `kbmc.db` copiée à chaud par l'API de sauvegarde SQLite (configuration : BMC
déclarées avec profils, IP dédiées, comptes et certificats ; hyperviseurs avec empreintes épinglées, périmètres et mots
de passe ; comptes administrateur et locaux, TOTP ; accès centralisé ; alertes, syslog, mises à jour ; secrets chiffrés ;
état et journaux des BMC (SEL, Lifecycle Log, tâches) ; journal des requêtes ; index du cache de médias ; journal
d'audit chaîné ; jetons d'API (empreintes) ; révisions de la configuration ; réglages de la sauvegarde planifiée),
`master.key` (clé maîtresse des secrets), `tls/` (certificat HTTPS de l'administration, certificat et clé de chaque
BMC), `ssh/` (clés d'hôte SSH des BMC : empreintes inchangées), `enroll-code` s'il existe. **Non sauvegardés** : les
images du cache de médias (elles sont sur le datastore ; l'index reste, une image absente est re-téléchargée), les
archives de mise à jour, les sessions ouvertes.

**Format** `.kbak` v1, commun aux applis du projet : nom `kbmc-<nom d'hôte>-<AAAAMMJJ-HHMMSS>-v<version>.kbak`,
magique `KBAK1`, en-tête JSON lisible (appli, version, date, hôte, SHA-256 de l'archive, paramètres scrypt et
AES-256-GCM), puis archive tar + zstd chiffrée AES-256-GCM (clé scrypt N = 2^15, r = 8, p = 1 depuis la phrase de
passe, en-tête authentifié), `manifest.json` avec le SHA-256 de chaque élément.

**Page** :
- **État** : dernière tentative, dernière réussite, prochaine sauvegarde planifiée, destination ; **Sauvegarder
  maintenant** (fichier gardé sur l'appliance et envoyé à la destination si elle est réglée). La dernière réussite est
  aussi affichée au tableau de bord.
- **Sauvegarde planifiée** : quotidienne (02:00 par défaut) ou hebdomadaire (jour), heure de l'appliance, fichiers
  gardés sur la destination (14 par défaut, seuls les fichiers de cette appliance sont comptés), destination **SMB 2/3**
  (serveur, partage, dossier, utilisateur, domaine, mot de passe), **NFS v3** (serveur, export, dossier ; sans montage,
  par libnfs) ou **SFTP** (serveur, port, dossier, utilisateur, mot de passe ; clé d'hôte enregistrée au premier
  contact), phrase de passe (12 caractères au moins). Mot de passe de la destination et phrase de passe chiffrés par
  la clé maîtresse de l'appliance, jamais réaffichés. **Tester la destination** écrit, relit, liste puis supprime un
  petit fichier. Une seule sauvegarde par échéance, pas de rattrapage multiple après un arrêt. Un échec est inscrit au
  journal d'audit, aux erreurs du service (alerte e-mail si **Alertes** est réglé) et au syslog distant.
- **Sauvegardes sur l'appliance** (5 dernières, fichiers envoyés, sauvegarde automatique faite avant chaque
  restauration) et **sur la destination** : téléchargement dans le navigateur, suppression.
- **Restaurer une sauvegarde** : fichier de l'appliance, de la destination ou envoyé (**Envoyer un fichier .kbak**),
  phrase de passe, **Aperçu** (en-tête, éléments, tailles) puis **Restaurer** avec ré-authentification : code TOTP si le
  compte a la double authentification, sinon mot de passe.

**Restauration** : contrôles (appli kbmc, version de la sauvegarde ≤ version installée, phrase de passe, SHA-256 de
l'archive et de chaque élément, base et clé maîtresse lisibles), **sauvegarde automatique de l'état courant**, arrêt
des écoutes des BMC (IP dédiées retirées), remise des fichiers et de la base, migrations de la base si la sauvegarde
vient d'une version antérieure, rechargement de la configuration, écoutes reposées avec les **IP dédiées et les
certificats restaurés** (mêmes empreintes TLS et SSH), réseau d'administration et nom d'hôte réappliqués, service
relancé si le certificat HTTPS de l'administration change. Les sessions sont fermées : se reconnecter avec les comptes
de la sauvegarde. Le mot de passe du compte console `kbmc-ops` n'est pas dans la sauvegarde (seule l'empreinte du mot
de passe administrateur y est) : il reste celui de l'appliance où l'on restaure, jusqu'au prochain changement du mot de
passe administrateur. Sur une appliance de remplacement, éteindre l'ancienne avant : la sauvegarde ramène son adresse
d'administration et les IP dédiées des BMC.

**Assistant de premier démarrage** : **Restaurer une sauvegarde** dès le début (avec le code d'enrôlement, ou après la
connexion avec le mot de passe de l'OVF) : fichier `.kbak` envoyé ou pris sur une destination (SMB, NFS, SFTP :
**Lister**), phrase de passe, **Aperçu**, **Restaurer** ; puis proposition de la sauvegarde planifiée.

**API** (rôle administrateur, chaque action au journal d'audit `appbackup.*`) : `GET /api/v1/appbackup` (réglages sans
secrets, sauvegardes locales, état), `GET /api/v1/appbackup/remote` (liste de la destination), `POST
/api/v1/appbackup/run` `{send}`, `GET /api/v1/appbackup/files/<nom>` et `GET /api/v1/appbackup/remote/<nom>`
(téléchargement), `DELETE /api/v1/appbackup/files/<nom>`, `POST /api/v1/appbackup/upload` (corps brut, en-tête
`X-Kbmc-Fichier`), `POST /api/v1/appbackup/preview` `{source: local|remote, name, passphrase}`, `POST
/api/v1/appbackup/restore` (mêmes champs + `code` ou `password`), `GET|PUT /api/v1/appbackup/settings` (`password` et
`passphrase` en écriture seulement), `POST /api/v1/appbackup/test` `{destination?, password?}`. Erreurs :
`{"detail", "key": "appbackup.<code>", "erreur"}` (`phrase`, `integrite`, `appli`, `version`, `destination`…).

**Flux sortants** vers la destination : SMB 445/TCP ; NFS 2049/TCP, 111/TCP (portmapper) et le port mountd du serveur ;
SFTP 22/TCP (réglable). Paquets de l'OVA : `smbclient`, `libnfs14`, `sshpass`, `openssh-client`,
`python3-zstandard`, `zstd`.

## 9. Schémas vivants

Menu **Schémas** (et tableau de bord) : architecture de l'appliance, liaisons BMC ↔ IP dédiée ↔ VM ↔ hôte (état
d'alimentation relu à l'affichage), flux du média virtuel, de la console et du SOL. Dessinés côté serveur avec les
valeurs réelles (`GET /api/schemas/<nom>.svg?langue=fr|en&theme=clair|sombre`), mêmes gabarits que la page
autonome de la documentation (`python3 tools/docs/schemas.py`).

## 10. Ports et flux réseau

Menu **Ports** (composant Ports commun aux applis du projet) : un schéma par façon de déployer, façon topologie NSX
(onglets **BMC en alias IP**, **VLAN dédié aux BMC**, **Avec pare-feu**, **Services réseau**, **Poste de
développement** ; chaque flèche porte « port/protocole » et part de qui ouvre la connexion ; trait plein = TCP,
tirets = UDP, pointillé = autre (ICMP) ; pastille en tirets = flux facultatif), puis un tableau à trois colonnes
(Source → Destination, Port, Protocole, avec badge « optionnel » et note courte) et un bouton **Copier** (liste texte
pour l'équipe pare-feu). Sous le composant : les ports ouverts à l'instant par le pare-feu de l'appliance et le
relevé interne. Aucune commande de pare-feu n'est fournie : le schéma **Avec pare-feu** et le tableau donnent les
flux à autoriser.

Source unique : `tools/docs/ports_data.py` ; `python3 tools/docs/schema-ports.py` génère `docs/images/ports-*.svg`,
[ports.md](ports.md), [ports.en.md](ports.en.md), la page autonome `docs/ports.html` et, pour l'interface,
`kbmc/static/admin/ports-data.js` et `ports.css` (feuille séparée : la politique CSP `style-src 'self'` interdit le
CSS en ligne). `tools/docs/test_ports_schemas.py` (tests communs) vérifie que ces fichiers sont à jour, que les liens
touchent leurs boîtes et que les textes tiennent dedans ; `tests/test_ports.py` vérifie que le tableau correspond au
modèle de configuration et au pare-feu de l'OVA.

Entrants, par IP dédiée de BMC : **443/TCP** (web, Redfish, console, téléversement), **22/TCP** (CLI SSH, console
série), **623/UDP** (IPMI, SOL) ; sur l'IP d'administration : **443/TCP**. Sortants : vCenter **443/TCP**, hôte
ESXi **443/TCP** (console WebMKS) et `sol_port`/TCP (SOL), serveurs d'images 80, 443, 445, 2049 (111)/TCP, DNS 53,
NTP 123/UDP. Les ports des BMC se changent par BMC (`bmcs[].services.https_port`, `ssh_port`, `ipmi_port`) : le
service kbmc met alors à jour les ensembles `ports_tcp` / `ports_udp` du pare-feu de l'appliance
(`appliance/nftables.conf`), sans redémarrage.

**Relevé interne** (carte en bas de la page, API `GET /api/ports/releve`, lecture seule) : l'appliance exécute
`ss -H -tulpn` à l'ouverture de la page (bouton **Relever** pour recommencer) et affiche chaque socket en écoute
(protocole, adresse locale, port, processus quand il appartient au service kbmc). Le relevé est comparé aux ports ouverts par
le pare-feu de l'appliance : ports attendus mais absents, ports en écoute hors de cette liste (les adresses de bouclage 127.0.0.0/8 et ::1 sont
exclues, elles ne sont pas joignables du réseau) ; « Conforme aux ports ouverts » sinon. `tests/test_ports.py`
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

## 13. Ce que la simulation ne fait pas (0.3.0)

- Mise à jour de micrologiciel : inventaire seulement (les versions se règlent dans la définition de la BMC).
- Configuration RAID : le contrôleur et les disques de la VM sont présentés, aucun disque virtuel n'est créé.
- Second lecteur (*Virtual Removable Disk*) : présenté, non raccordable (la VM n'a qu'un lecteur CD).
- Réinitialisation de la BMC (`racadm racreset`, `Manager.Reset`) : journalisée, le service reste disponible.
- Attributs BIOS autres que `BootMode` : mémorisés et rendus, sans effet sur la VM.
- Capteurs (températures, ventilateurs, alimentations) : valeurs fixes cohérentes avec l'état d'alimentation.
- Dans les BMC simulées : annuaires (AD/LDAP), SNMP, alertes, Telemetry absents (l'administration de l'appliance,
  elle, a Keycloak, Active Directory, alertes et syslog : sections 2 et 14).
- iLO : console HTML5 seulement (pas de console .NET ni Java) ; *Virtual Folder* et disquette virtuelle présentés,
  non raccordables. XCC : membres `EXT2-4` et `RDOC1-2` présentés, seul `EXT1` monte une image. IMM2 : pas de
  média virtuel par Redfish (comme le matériel).

## 14. Exploitation

- Service : `kbmc.service` (compte système `kbmc`, capacités `CAP_NET_BIND_SERVICE`, `CAP_NET_ADMIN` pour les
  alias, `CAP_NET_RAW` pour ping / arping ; système en lecture seule sauf `/var/lib/kbmc`).
- Réseau, nom d'hôte, fuseau et NTP de la configuration : appliqués par `kbmc-systeme.path` / `kbmc-systeme.service`
  (root) à chaque modification, qui réécrit aussi la bannière de la console (`/etc/issue.d/kbmc.issue`).
- Compte console `kbmc-ops` : mot de passe déposé par le service (`/var/lib/kbmc/console.demande`, 0600) et appliqué
  par `kbmc-console.path` / `kbmc-console.service` (root, `kbmc-ctl console-password`), qui efface le fichier.
- État : `/var/lib/kbmc` (base SQLite, clé maîtresse `master.key` qui chiffre les secrets, certificats, clés d'hôte
  SSH des BMC, cache de médias, code d'enrôlement `enroll-code` tant qu'aucun compte n'existe).
- Journal : `journalctl -u kbmc`. L'appliance n'ayant pas de SSH d'administration, un échec du premier démarrage ou
  un arrêt du service en erreur est affiché sur la console de la VM (`/etc/issue.d/`, unité `kbmc-echec.service`).
- Actions root de l'administration (redémarrer, éteindre, relancer le service après un nouveau certificat, installer
  une mise à jour) : demande déposée par le service (`/var/lib/kbmc/action.demande`, 0600) et exécutée par
  `kbmc-action.path` / `kbmc-action.service` (`kbmc-ctl action`, liste fermée d'actions, demande de plus de
  10 minutes refusée).

Menus de l'administration (groupe **Administration**, ordre commun aux applis du projet) :

| Menu | Contenu | Rôle |
|---|---|---|
| Accès & sécurité | méthodes d'accès, Keycloak, Active Directory, comptes locaux, jetons d'API (section 2) | admin |
| Réglages | journal des requêtes non implémentées, conservation du journal des requêtes | admin |
| Système | Machine (nom, système, version, en service depuis, charge, mémoire, heure synchronisée ou non, fuseau, NTP) ; Réglages de la machine ; Réseau (DHCP ou statique, passerelle, DNS, domaines) ; Certificat HTTPS (sujet, émetteur, validité, empreinte ; Importer PEM + clé, Régénérer l'autosigné : le service redémarre) ; Alimentation (Redémarrer, Éteindre, ré-authentification) | lecture, réglages admin |
| Mises à jour | version installée, disponible, notes ; source : Releases GitHub (`gregoryrochevirt/kbmc`), Releases GitLab (`https://<gitlab>/api/v4/projects/<id>`, jeton facultatif), Serveur HTTP (dossier avec `latest.json`, archive, `SHA256SUMS`), Fichier déposé ; Vérifier / Appliquer | lecture, appliquer admin |
| Configuration | export, import avec aperçu, révisions (section 8) | admin |
| Alertes | problèmes en cours (erreurs du service des dernières 24 h, disque des médias plein à plus de 90 %) ; serveur d'envoi (Relais SMTP, Gmail, Microsoft 365, Outlook.com, avec mot de passe ou mot de passe d'application), destinataires, e-mail d'essai, rapport quotidien ou hebdomadaire ; un e-mail par nouveau problème, au plus un par heure | admin |
| Journaux | serveur syslog distant (RFC 5424, UDP / TCP / TLS, journaux du service et entrées d'audit), message d'essai ; paquet de logs pour le support (version, machine, configuration sans secrets, journal du service, audit, requêtes non implémentées) | admin |
| Journal d'audit | date, acteur, méthode (local, Keycloak, Active Directory, jeton, console, enrôlement), action, objet, résultat, adresse ; filtres Réussis / Échecs / Changements / Connexions ; **Vérifier la chaîne** (empreintes SHA-256 chaînées : première entrée modifiée, supprimée ou insérée) | lecture |
| Ports, À propos | sections 10 et 11 | lecture / sans session |

Mise à jour : l'archive `kbmc-<version>.tar.gz` de la release (même contenu que l'archive du code source servie par
l'appliance) est contrôlée (empreinte `SHA256SUMS`, membres sous `kbmc-<version>/` seulement, pas de lien ni de
`..`, version conforme au nom), puis installée par root dans `/opt/kbmc` (copie précédente dans `/opt/kbmc.prev`,
`kbmc-ctl` et unités systemd repris de l'archive) et le service est relancé ; le résultat s'affiche dans **Dernière
installation**. Les paquets Debian ne changent pas : une nouvelle OVA est livrée quand les notes de version le
demandent.

API commune (`/api/v1/…`, anglais) : `me`, `access` (`oidc`, `ad`, `local`, `tokens`), `auth` (`methods`, `login`,
`totp`, `logout` ; `GET /auth/oidc` → `/auth/callback`), `system` (`host`, `network`, `tls`, `tls/selfsigned`,
`power`), `updates` (`check`, `apply`, `source`, `upload`), `config`, `alerts` (`test`, `secret`), `logs`
(`syslog`, `syslog/test`, `bundle`), `audit` (`verify`), `settings`, `ports`, `about`. Erreurs
`{"detail": "<texte FR>", "key": "<clé>", "erreur": "<texte dans la langue demandée>"}`. Les chemins français de la
0.2.0 (`/api/moi`, `/api/comptes`, `/api/connexion`, `/api/config/apercu`…) restent servis en alias pendant une
version.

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

`tools/essais/acces-admin.py URL <mdp-seul|totp-ovf|enrolement|pages> …` conduit l'accès administrateur et
l'assistant « Premier démarrage » dans un navigateur sans affichage, puis capture les pages de l'administration
commune en français / anglais, clair / sombre ; `tools/essais/socle-api.py URL UTILISATEUR MDP [--syslog H:P]
[--smtp H:P] [--maj] [--tls]` vérifie l'API `/api/v1` d'une appliance déployée (jetons, ré-authentification, syslog,
e-mail d'essai, paquet de support, mise à jour réelle par l'archive du code source, certificat régénéré, chaîne
d'audit). `vm.py ecran` et `vm.py taper` lisent et pilotent la console de la VM (compte `kbmc-ops`,
`sudo kbmc-ctl reset-admin`).
