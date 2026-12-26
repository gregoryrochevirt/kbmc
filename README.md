# kbmc — BMC simulator

kbmc is an appliance (OVA, HTTPS web administration) that makes virtual machines look like physical servers. Each
linked VM gets a **simulated BMC on its own dedicated IP address**, with its own certificate, and every action taken
on that BMC is **really executed on the VM** through the hypervisor API: power, one-time boot, BIOS boot mode,
virtual media actually mounted on the VM's CD drive, HTML5 console of the VM screen, serial over LAN.

Typical uses: training, and testing deployment tooling (OS installation through virtual media, Ansible, Redfish
scripts, vendor command-line tools) without hardware.

**Status: 0.4.1.** Nine simulated solutions on **VMware vSphere** VMs: **Dell iDRAC 8 / 9 / 10, HPE iLO 5 / 6 / 7,
Lenovo XCC / XCC2 / IMM2**–compatible. The study lists the hypervisors planned next (Proxmox VE, KVM/libvirt,
XCP-ng, Hyper-V).

## Screenshots

Taken from a demo instance with sample data (light and dark themes, English and French interface). Product names
describe compatibility only; the reproduced interfaces carry a permanent "kbmc simulator" banner.

| | |
|---|---|
| ![Dashboard](docs/screenshots/admin-dashboard-dark-en.png) | ![New BMC](docs/screenshots/admin-new-bmc-light-en.png) |
| **Appliance dashboard**: every simulated BMC with its dedicated IP, linked VM, power state, licence and listeners (HTTPS, SSH, IPMI). | **New BMC wizard**: pick the VM of the hypervisor inventory that will play the physical server. |
| ![iDRAC 9 dashboard](docs/screenshots/idrac9-dashboard-light-en.png) | ![iDRAC 9 storage](docs/screenshots/idrac9-storage-dark-fr.png) |
| **iDRAC 9-compatible interface**: health, system information and live console preview of the linked VM. | **iDRAC 9-compatible interface** (French UI): physical disks built from the VM's real disks. |
| ![iLO 6 overview](docs/screenshots/ilo6-information-dark-en.png) | ![XCC2 home](docs/screenshots/xcc2-home-light-en.png) |
| **iLO 6-compatible interface**: overview, status and integrated remote console. | **XClarity Controller 2-compatible interface**: health summary, system information and console preview. |
| ![Ports](docs/screenshots/admin-ports-dark-en.png) | ![About](docs/screenshots/admin-about-light-fr.png) |
| **Ports**: flow diagram per deployment (tabs), three-column flow table, appliance firewall ports. | **About** (French UI): version, authors, licence and source code archive. |

## What a simulated BMC offers (0.4.1)

| Family | Web interface (HTTPS 443) | Redfish (HTTPS 443) | SSH (22) | IPMI over LAN (623/udp) |
|---|---|---|---|---|
| iDRAC 8 / 9 / 10 | Dashboard, System, Storage, Configuration, Maintenance, iDRAC Settings | Dell tree and OEM resources (Attributes, jobs, LC service, Import/ExportSystemConfiguration, DellSystem…) | `racadm` (getsysinfo, serveraction, remoteimage, get/set iDRAC.* and BIOS.*, jobqueue, getsel, lclog) | manufacturer 674 |
| iLO 5 / 6 / 7 | Information, System Information, Firmware, Remote Console & Media, Power & Thermal, iLO Dedicated Network Port, Administration, Security | HPE tree with `Oem.Hpe` (InsertVirtualMedia / BootOnNextServerReset, PowerButton, IML and iLO Event Log, accounts with LoginName and Privileges, LicenseService); case-insensitive paths, trailing-slash URIs on iLO 5 | SMASH CLP `</>hpiLO->` (show / set / cd / start / stop / reset, `power`, `vm cdrom`, `uid`, `vsp`) | manufacturer 47196 |
| XCC / XCC2 | Home, Events, Inventory, Utilization, Storage, Remote Console, Firmware Update, Server Configuration, BMC Configuration | Lenovo tree with `Oem.Lenovo` (VirtualMedia EXT1 InsertMedia, Bios/Pending, FoD keys, BootToBIOSSetup) | `system>` CLI (power, reset, vpd, syshealth, readlog, users, ifconfig, `rdmount -map`, `asu`, `pxeboot`, `console 1`) | manufacturer 19046 |
| IMM2 | System Status, Events, Server Management, IMM Management | reduced tree, as on the hardware (no virtual media) | `system>` CLI (`rdmount -r`) | manufacturer 19046 |

All families: virtual console (noVNC relayed to the VM console) with power, boot, keyboard and virtual media menus,
including mapping a local ISO; virtual media really mounted on the VM's CD drive (HTTP/HTTPS, NFS, CIFS); one-time
boot; RMCP+ cipher suites 3 and 17 with SOL relayed to the VM's network serial port; roles enforced in every
interface; DMTF error format. Each web interface reproduces the vendor's structure, navigation and field names with
kbmc's own visuals and a permanent "Simulateur kbmc" banner that links to the appliance's About page.

Every request is logged; requests to resources the simulation does not implement are flagged as such, so the
coverage needed by a tool can be measured.

## The appliance

- Debian 13 OVA (no administration SSH: first-boot or service failures are shown on the VM console), HTTPS administration.
- Every web interface (administration, first-account setup, sign-in, each simulated BMC's interface and virtual
  console, standalone diagram page) in **French and English** (browser language at first visit) and in **light and
  dark** themes (system theme followed live, no flash), with remembered Auto / Light / Dark and FR / EN selectors.
  Redfish, racadm and IPMI answers stay in English, as on the hardware. `tools/i18n-check.py` checks that no
  displayed text is left untranslated.
- **Administrator access** (common to the project's appliances): OVF deployment properties grouped as System
  (host name, NTP), Network (IPv4 address / prefix, gateway, DNS, search domain) and Administrator account
  (username, default `kbmc-admin`; password; "Enable two-factor authentication (TOTP)", **unchecked by default**),
  labels in French and English. Password left empty: an enrolment code `XXXX-XXXX-XXXX-XXXX` is shown on the VM
  console and the first page creates the account. Two-factor authentication is optional: when enabled (OVF
  property, first-account wizard or profile), the first sign-in shows a server-generated QR code with the secret
  below it; 5 failed sign-ins in 5 minutes from one address are refused for 5 minutes. First-start wizard with the
  common steps: enrolment code, administrator account, two-factor authentication, Machine (host name, time zone,
  NTP), Central access (Keycloak, Active Directory), Done.
- **Administration common to the project's local apps** (only the appliance administration; the simulated
  iDRAC / iLO / XCC interfaces keep their own accounts): sign-in with local accounts (always enabled, fallback),
  **Keycloak (OIDC**, authorization code + PKCE, `id_token` checked against the JWKS, groups → roles, defaults
  `dl-kbmc-fc` / `dl-kbmc-rw` / `dl-kbmc-ro`) and **Active Directory (LDAPS**, bind account, nested groups);
  roles **reader**, **operator** (simulated BMCs and media), **admin**; **API tokens** (shown once, only the hash is
  kept). Menus in the common order: Access & security, Settings, System (machine, host name / time zone / NTP,
  network, HTTPS certificate import or regeneration, restart / shut down with re-authentication), Updates (GitHub or
  GitLab releases, HTTP server, uploaded file; checked `SHA256SUMS`), Configuration (export, preview, apply,
  revisions), Alerts (SMTP relay, Gmail, Microsoft 365, Outlook.com; test e-mail, current problems, scheduled
  report), Logs (remote syslog RFC 5424 over UDP / TCP / TLS, support bundle), Audit log (method, result, address,
  filters, **chained SHA-256 hashes** with a "Verify the chain" button), Ports, About; user menu with My account,
  Language, Theme, About, Sign out. API under `/api/v1/…` (0.2.0 French paths kept as aliases for one version).
- **Console and recovery**: bilingual console banner (address, certificate fingerprint, administrator account,
  enrolment code, recovery procedure). The console account `kbmc-ops` gets the administrator password (OVF, then
  enrolment and password changes) and may only run `sudo /usr/sbin/kbmc-ctl`; root stays locked, no SSH server.
  Forgotten password:
  1. Open the VM console and sign in with the console account `kbmc-ops`.
  2. Run `sudo kbmc-ctl reset-admin`: it removes the administrator password and TOTP secret, closes open sessions,
     writes a new enrolment code, rewrites the banner and prints the code (audit entry `admin.reset`, actor
     `console`).
  3. Open `https://<address>/` and create the account again with the enrolment code.
- vCenter declaration with pinned TLS fingerprint and a mandatory **scope** (VM name prefix, hosts, datacenters):
  kbmc never touches a VM outside it.
- Wizard: BMC solution → VM from the inventory → dedicated IP (free-address check) + certificate (self-signed or
  imported).
- Media cache: an image is downloaded once (HTTP/HTTPS, NFS, CIFS), uploaded once per datastore and mounted.
- **Single configuration file** (`format: kbmc-config`, `version: 1`, YAML or JSON) describing the whole appliance:
  export, difference preview and apply from the interface and the API, read at first boot from an OVF property.
  Secrets are either absent or encrypted with a passphrase (scrypt, then AES-256-GCM). JSON Schema:
  [docs/kbmc-config.schema.json](docs/kbmc-config.schema.json); example:
  [docs/exemples/kbmc-config-exemple.yaml](docs/exemples/kbmc-config-exemple.yaml).
- **Application backup** (encrypted `.kbak` file, different from the configuration file): see
  [Application backup](#application-backup) below.
- Live diagrams (architecture, BMC ↔ IP ↔ VM ↔ host, virtual media / console / SOL) drawn with real values;
  standalone page: [docs/kbmc-schemas.html](docs/kbmc-schemas.html).
- **Ports** page (common Ports component of the project's apps): one NSX-style topology diagram per way of deploying
  (BMCs as IP aliases, dedicated BMC VLAN, with firewalls, network services, development workstation), each arrow
  labelled "port/protocol" from the side that opens the connection, then a three-column table (Source → Destination,
  Port, Protocol) with a **Copy** button; below it, the ports currently opened by the appliance firewall and a live
  listing of the listening sockets. No firewall commands: the diagrams and the table give the flows to allow. The
  appliance firewall opens exactly the administration port and the listening ports of the declared BMCs.
  Documentation: [docs/ports.en.md](docs/ports.en.md) (English), [docs/ports.md](docs/ports.md) (French) and the
  standalone page [docs/ports.html](docs/ports.html) (French / English), generated from `tools/docs/ports_data.py`.

  | Flow | Port | Protocol |
  |---|---|---|
  | Administration (appliance IP) | 443 | TCP |
  | Each BMC: web, Redfish, console | 443 | TCP |
  | Each BMC: SSH CLI, serial console | 22 | TCP |
  | Each BMC: IPMI, SOL | 623 | UDP |
  | Appliance → vCenter | 443 | TCP |
  | Appliance → ESXi host (VM console; SOL serial port) | 443; `sol_port` | TCP |
  | Appliance → image servers | 80, 443, 445, 2049, 111 | TCP |
  | Appliance → backup destination (SMB, NFS + portmapper and mountd, SFTP) | 445, 2049, 111, mountd, 22 | TCP |
  | Appliance → DNS, NTP | 53; 123 | TCP+UDP; UDP |
- **About** page: version, OVA build, authors, licence text and the source code of the running version (AGPL §13).

## Application backup

**Administration › Application backup** saves and restores the **whole state** of the appliance. It is not the
configuration file:

| | Configuration file (`kbmc-config`) | Application backup (`.kbak`) |
|---|---|---|
| Purpose | describe / reproduce an installation | put the appliance back **exactly** as it was |
| Content | chosen settings, optional secrets | the whole state: full database, master key, certificates, SSH keys, accounts, tokens, logs, audit |

- **Content**: the `kbmc.db` database copied hot with the SQLite backup API (declared BMCs with profiles, dedicated
  IPs, accounts and certificates; hypervisors with pinned fingerprints, scopes and passwords; administrator and local
  accounts, TOTP; central access, alerts, syslog, updates; encrypted secrets; BMC state and logs; request log; media
  cache index; chained audit log; API tokens (hashes); configuration revisions; scheduled backup settings), the master
  key of the secrets, the HTTPS certificate of the administration, the certificate and key of each BMC, the SSH host
  keys of the BMCs. Not saved: media cache images (they are on the datastore; the index stays), update archives, open
  sessions.
- **Format** `.kbak` v1, common to the project's apps: `kbmc-<host>-<YYYYMMDD-HHMMSS>-v<version>.kbak`, readable
  JSON header (app, version, date, host, SHA-256), tar + zstd archive encrypted with AES-256-GCM (scrypt key N=2^15,
  r=8, p=1 from a passphrase, header authenticated), `manifest.json` with the SHA-256 of every item.
- **Scheduled backup**: daily (02:00 by default) or weekly, retention of N files on the destination (14 by default),
  destinations **SMB 2/3**, **NFS v3** (libnfs, no mount) and **SFTP**; destination password and passphrase encrypted
  with the appliance master key, never shown again; **Test the destination**; last success on the dashboard; a failure
  is written to the audit log, raised as a service error (e-mail alert when Alerts is set) and sent to remote syslog.
  Manual backup and browser download too.
- **Restore** from the page (file on the appliance, on the destination or uploaded; preview; re-authentication with a
  fresh TOTP code, or the password for an account without TOTP) or from the **first-start wizard** ("Restore a
  backup", file or destination + passphrase, right from the start). Checks: app, backup version ≤ installed version
  (database migrations applied), passphrase, integrity. The current state is backed up automatically first; BMC
  listeners are stopped, state put back, then BMCs come back **with their dedicated IPs and identical certificates
  (TLS and SSH fingerprints)**.
- API `/api/v1/appbackup` (list, run, download, upload, preview, restore, settings, test), every action in the audit
  log. Outbound flows: SMB 445/TCP, NFS 2049/TCP + 111/TCP (portmapper) and the server's mountd port, SFTP 22/TCP.

## Documentation

- User and operator guide (French): [docs/guide.md](docs/guide.md)
- Study, scope and legal framework (French): [docs/etude-simulateur-bmc.md](docs/etude-simulateur-bmc.md)
- Changes: [CHANGELOG.md](CHANGELOG.md)

## Building and testing

```sh
python3 -m pytest tests tools/docs        # unit tests (fake hypervisor; ipmitool tests if ipmitool is installed)
python3 tools/config-schema.py            # regenerate docs/kbmc-config.schema.json from the validation model
python3 tools/docs/schemas.py             # regenerate docs/schemas/*.svg and docs/kbmc-schemas.html
python3 tools/docs/schema-ports.py        # regenerate docs/ports*.md, docs/ports.html, docs/images/ports-*.svg, ports-data.js, ports.css
python3 tools/i18n-check.py               # untranslated text in the web interfaces and appliance messages
appliance/build-ova.sh 0.4.1              # dist/kbmc-0.4.1.ova (mmdebstrap, no root needed)
```

## Authors

Gregory Roche and Claude Code.

> “Artificial intelligence is amazing — don't trust it.”
> kbmc was written with the help of an AI: for all its talents, it sometimes gets things wrong, exactly like humans
> do. Check your backups 😊

## License

kbmc is free software under the **GNU Affero General Public License v3.0 or later** ([LICENSE](LICENSE)). The
appliance serves the licence text (`/licence`) and the source code of the running version
(`/source/kbmc-<version>.tar.gz`), linked from its About page.

## Legal

kbmc is not affiliated with, endorsed by or sponsored by Dell Technologies, Hewlett Packard Enterprise, Lenovo or
Broadcom. iDRAC, PowerEdge, iLO, XClarity, vSphere and other product names are trademarks of their respective
owners; they are used only to describe compatibility. The simulated web interfaces reproduce structure, navigation
and field names only: no logo, icon, image, front-end code, help text or visual composition of any vendor is copied.
noVNC (MPL-2.0) is used from the Debian package.
