# Changelog

## 0.4.1 — 2026-12-26 — Release of the application backup

- First published release of the application backup (`.kbak`) and of the Ports page in the common format described
  under 0.4.0 below; 0.4.0 was tagged but never distributed.
- Unit test of the NFS destination: the sample server address is now a documentation address (RFC 5737).

## 0.4.0 — 2026-12-26 — Application backup (.kbak) and Ports page in the common format

### Application backup

- New **Administration › Application backup** page (French "Sauvegarde de l'application"), light and dark, French
  and English. The backup file is **not** the configuration file: the configuration (`kbmc-config`) describes chosen
  settings; the backup puts the appliance back exactly as it was.
- **`.kbak` v1 file** (format common to the project's apps, module `kbmc/appbackup.py`):
  `kbmc-<host>-<YYYYMMDD-HHMMSS>-v<version>.kbak`, magic `KBAK1`, readable one-line JSON header (app, version,
  created, host, SHA-256 of the archive, scrypt and AES-256-GCM parameters), tar + zstd archive encrypted with
  AES-256-GCM (scrypt key N=2^15, r=8, p=1, header as associated data), `manifest.json` with size and SHA-256 of every
  item under `data/`.
- **Content** (`kbmc/sauvegarde.py`): `kbmc.db` copied hot with the SQLite backup API (sessions and pending enrolment
  steps removed from the copy), `master.key`, `tls/` (administration HTTPS certificate and key, certificate and key of
  each BMC), `ssh/` (SSH host keys of the BMCs), `enroll-code` when present. Not saved: media cache images (on the
  datastore; the index is kept and marked "not local" when the image is missing), update archives.
- **Restore**: app, version (≤ installed) and integrity checks, restored database and master key opened before
  anything is touched, **automatic backup of the current state**, BMC listeners stopped (dedicated IPs removed),
  files and database put back, database migrations, configuration reloaded, listeners started again with the restored
  dedicated IPs, certificates and SSH keys, admin network and host name re-applied by root, service restarted when the
  administration certificate changes. Sessions are closed.
- **Scheduled backup**: daily (02:00 by default) or weekly, checked every 30 s by the service, one run per due time
  (no repeated catch-up after a shutdown), retention of N files of this appliance on the destination (14 by default),
  5 local copies. Destinations **SMB 2/3** (`smbclient`), **NFS v3** (libnfs through ctypes, no mount, no root),
  **SFTP** (`sftp` + `sshpass`, host key recorded on first contact); destination password and passphrase encrypted
  with the appliance master key (key-value store, not in the configuration file), never returned. "Test the
  destination" writes, reads back, lists and deletes a file. Last attempt / last success on the dashboard; a failure
  is audited (`appbackup.run`, result failed), added to the service errors (e-mail alert when Alerts is set) and logged
  (remote syslog).
- **API** `/api/v1/appbackup` (admin role): list, `remote`, `run`, `files/<name>` (download, delete), `remote/<name>`,
  `upload`, `preview`, `restore` (re-authentication: fresh TOTP code for an account with two-factor authentication,
  otherwise password), `settings` (GET/PUT), `test`. Every action in the audit log (`appbackup.*`). Errors carry
  `key: appbackup.<code>`.
- **First-start wizard**: "Restore a backup" step right from the start (button under the enrolment code, or first step
  after signing in with the OVF password): uploaded `.kbak` file or destination (SMB, NFS, SFTP) + passphrase,
  preview, restore (`/api/v1/setup/restore`, `/restore/upload`, `/restore/remote`); "Scheduled backup" step before
  Done (daily 02:00, 14 files suggested). `GET /api/v1/setup/status` lists the steps `restore` and `backup`.
- **Ports**: outbound flows to the backup destination (SMB 445/TCP, NFS 2049/TCP, portmapper 111/TCP and the server's
  mountd port, SFTP 22/TCP) in the "Network services" diagram and the flow table.
- OVA: Debian packages `libnfs14`, `sshpass`, `python3-zstandard` added (`smbclient`, `openssh-client`, `zstd` already
  there).
- Tests: `tests/test_appbackup.py` (format, module) and `tests/test_sauvegarde.py` (round trip in place and to a new
  appliance compared item by item, wrong passphrase, other app and newer version refused, rights and
  re-authentication, settings, scheduling and retention, failure reporting, restore from the wizard).

### Ports page in the common format

- **What**: the Ports page uses the Ports component common to the project's apps: one NSX-style topology diagram per
  way of deploying (tabs **BMCs as IP aliases**, **Dedicated BMC VLAN**, **With firewalls**, **Network services**,
  **Development workstation**), product logos (VMware, Keycloak, GitHub; Simple Icons, CC0), each arrow labelled
  "port/protocol" from the side that opens the connection, TCP solid / UDP dashed / other (ICMP) dotted, dashed badge
  = optional flow; then a three-column table (Source → Destination, Port, Protocol, "optional" badge, short note) with
  a **Copy** button. The ports currently opened by the appliance firewall and the internal listing (`ss -H -tulpn`)
  stay below. Same rendering in `docs/ports.html`, `docs/ports.md` and the new `docs/ports.en.md`.
- **Removed**: the firewall rules appendix (nftables ruleset and generic rule table) and the nine-column flow table
  (direction, service, encryption, default and setting columns). Every flow keeps its port and protocol; combined
  entries are split (NFS 2049 / portmapper 111, LDAPS 636 / StartTLS 389, syslog 514 / TLS 6514, updates 443 / 80).
- **How**: single source `tools/docs/ports_data.py`; `tools/docs/schema-ports.py` generates the diagrams
  (`docs/images/ports-*.svg`, replacing `docs/schemas/ports-*.svg`), the documents and, for the interface,
  `kbmc/static/admin/ports-data.js` and `ports.css` (separate style sheet: the interface CSP is `style-src 'self'`).
  `tools/docs/ports.py`, the `/api/ports/<mode>.svg` route and the flow tables of `kbmc/ports.py` are removed;
  `GET /api/ports` now returns only the open ports. Common tests `tools/docs/test_ports_schemas.py`;
  `tests/test_ports.py` adapted.
- **Why**: the former tables were too heavy; a firewall administrator needs source, destination, port and protocol,
  and the same look in every app of the project.

## 0.3.1 — 2026-12-26 — First-start wizard no longer shown again after an update

- The first-start wizard (Machine, Central access, Done) is shown only right after the administrator account is
  created (at deployment with the OVF password, or by enrolment), until **Done**. It used to come back once after an
  update of an appliance whose administrator already existed (0.2.0, or 0.3.0 left before **Done**). New key
  `assistant-a-faire` in the state database; the former `assistant-fini` key is no longer read.
- Test: `tests/test_socle.py::test_assistant_pas_apres_mise_a_jour`.

## 0.3.0 — 2026-12-26 — Administrator access and administration common to the project's apps

Only the administration of the appliance changes; the simulated iDRAC, iLO and XCC / IMM2 interfaces are unchanged.

### Administration common to the local apps

- **Roles** `reader` (Read-only), `operator` (Operator: create, modify and delete simulated BMCs, purge the media
  cache) and `admin` (Administrator); each includes the previous one. The former `viewer` role is read as `reader`.
- **Access & security** page (replaces **Accounts**): sign-in methods, **Keycloak (OIDC)** (authorization code +
  PKCE S256, `id_token` verified against the JWKS, audience and issuer; groups claim → roles, defaults
  `dl-kbmc-fc` / `dl-kbmc-rw` / `dl-kbmc-ro`; "Sign in with Keycloak" button; Keycloak logout), **Active Directory
  (LDAPS)** (server pool, bind account, CA certificate, StartTLS, nested groups with `LDAP_MATCHING_RULE_IN_CHAIN`,
  test with a sample account), local accounts (always enabled: fallback; last sign-in, reset TOTP), **API tokens**
  (`Authorization: Bearer kbmc_…`, shown once, SHA-256 hash stored, role, optional expiry, revoke). Debian packages
  `python3-jwt` and `python3-ldap3` added to the OVA.
- **System** page: machine (host name, system, version, uptime, load, memory, time synchronised or not, time zone,
  NTP), machine settings, network, HTTPS certificate (import PEM certificate + key with key check, regenerate the
  self-signed one; the service restarts), power (restart, shut down) with password or TOTP re-authentication.
- **Updates** page: installed and available versions, release notes; sources GitHub releases, GitLab releases
  (optional token), HTTP server (`latest.json`), uploaded file; the `kbmc-<version>.tar.gz` archive is checked
  (`SHA256SUMS`, members, version) and installed by root (`/opt/kbmc`, previous copy in `/opt/kbmc.prev`), then the
  service restarts. Root actions go through `/var/lib/kbmc/action.demande` and the new `kbmc-action.path` /
  `kbmc-action.service` units (`kbmc-ctl action`, closed list).
- **Configuration** (was "Configuration file"): revisions of every configuration change (200 kept, YAML download).
  New configuration sections `access`, `alerts`, `syslog`, `updates`; new secrets `oidc_client_secret`,
  `ad_bind_password`, `smtp_password`, `updates_token`.
- **Alerts** page: current problems, SMTP relay / Gmail / Microsoft 365 / Outlook.com presets, password or app
  password, recipients, test e-mail, one e-mail per new problem (at most one per hour), daily or weekly report.
- **Logs** page: remote syslog (RFC 5424, UDP / TCP / TLS with CA, service logs and audit entries), test message,
  support bundle download.
- **Audit log** (was "Audit"): actor = account identifier (no more `admin:` prefix), method (local, Keycloak, Active
  Directory, token, console, enrolment), result and address columns, filters (succeeded, failures, changes, sign-ins),
  **chained SHA-256 hashes** checked by "Verify the chain" (`GET /api/v1/audit/verify`); common action names
  `auth.login`, `auth.logout`, `auth.refus`, `account.*`, `token.*`, `access.*`, `system.*`, `update.*`, `config.*`.
- **Settings** page for kbmc's own options (unimplemented-request log, request log retention).
- Menus in the common order (Access & security, Settings, System, Updates, Configuration, Alerts, Logs, Audit log,
  Ports, About at the foot) with role-based visibility; user menu (My account, Language, Theme, About, Sign out).
- First-start wizard: steps Machine, Central access and Done after the account (also after a first sign-in with the
  OVF password), step list on the left; common API `/api/v1/setup/*`.
- **API `/api/v1/…`** in English for every page; the 0.2.0 French paths stay as aliases for one version. Errors carry
  `detail` and `key` (`auth.reauth` for re-authentication).
- Tests: `tests/test_socle.py` (roles, tokens, Keycloak against a local OIDC provider, AD sign-in, audit chain,
  setup API, system, TLS, power, updates from an uploaded file and an HTTP server, revisions, alerts against a local
  SMTP server, syslog UDP, support bundle).

### Administrator access common to the appliances

- **OVF deployment properties** follow the common rule of the project's appliances: categories System
  (`kbmc.hostname`, new `kbmc.ntp`), Network (`kbmc.ip`, `kbmc.gateway`, `kbmc.dns`, new `kbmc.domain`) and
  Administrator account (new `kbmc.admin_user`, default `kbmc-admin`; `kbmc.admin_password`; new `kbmc.admin_totp`,
  boolean, unchecked by default), then Configuration file (`kbmc.config`, `kbmc.config_url`, `kbmc.passphrase`).
  Labels and descriptions in French with an English translation (`Strings xml:lang="en-US"`), shown according to the
  vSphere Client language. The password property no longer carries `MinLen(12)` (an empty value is allowed: enrolment
  code); its length is checked at first boot and a rejected value is reported on the console.
- **Default administrator account `kbmc-admin`** (was `admin`); username rule `^[a-z][a-z0-9_-]{2,31}$`, chosen at
  deployment or in the enrolment wizard.
- **Enrolment code** `XXXX-XXXX-XXXX-XXXX` (was an 8-digit "setup code"): enrolment code → username (prefilled) +
  password + confirmation + "Enable two-factor authentication (TOTP)" (checked by default in the wizard, can be
  unchecked).
- **Optional two-factor authentication, never imposed**: with `kbmc.admin_totp` checked, the first sign-in opens the
  "Enable two-factor authentication" screen before any session is created; without it, sign-in by password only. Still
  available later from **My account**, and can be disabled by entering a valid code.
- **QR code** generated server-side with the Debian package `python3-qrcode` (`SvgPathImage`, box size 8, border 2;
  replaces `segno`), inserted without `script` / `foreignObject`, with the secret below it in groups of 4 and the
  collapsed `otpauth://totp/kbmc (<host>):<account>?…&issuer=kbmc&algorithm=SHA1&digits=6&period=30` URI.
- When the password comes from the OVF (readable in the VM's vApp options), the first sign-in offers to change it
  (non-blocking).
- 5 failed sign-ins in 5 minutes from one address: HTTP 429 for 5 minutes. API messages aligned with the common
  wording (French source, English translation), e.g. "Invalid user name, password or code.".
- **Console**: bilingual banner `/etc/issue.d/kbmc.issue` rewritten at every boot and after each change (version,
  address, SHA-256 fingerprint of the administration certificate, administrator account, enrolment code while no
  account exists, recovery procedure). New console account **`kbmc-ops`** (locked in the OVA, gets the administrator
  password; `sudo` limited to `/usr/sbin/kbmc-ctl`; packages `sudo` and `login` added, `login` being no longer
  essential in Debian 13) and command **`/usr/sbin/kbmc-ctl`**: `reset-admin`, `enroll-code [--new]`, `version`.
- With DHCP, the DNS servers and search domain of the configuration are now written in the network file as well
  (they were only written for a static address).
- Upgrade note: an exported configuration file keeps its `admin.username`; files that omitted it now get
  `kbmc-admin`.
- Tests: `tests/test_acces.py` (OVF properties, first boot with and without password and TOTP, enrolment, TOTP at
  first sign-in, rate limit, banner, `reset-admin`).

## 0.2.0 — 2026-12-25

- New simulated solutions: **Dell iDRAC 8 and iDRAC 10**, **HPE iLO 5, iLO 6, iLO 7**, **Lenovo XCC, XCC2, IMM2**,
  each with its models, licences (virtual media and console only with the licences that include them), firmware
  version, serial number format, default account and IPMI identity (IANA 674, 47196, 19046).
- Web interfaces reproduced for each family (structure, navigation and field names; kbmc's own visuals): iLO
  (Information, System Information, Firmware, Remote Console & Media, Power & Thermal, Network, Administration,
  Security), XCC / XCC2 (Home, Events, Inventory, Utilization, Storage, Remote Console, Firmware Update, Server
  Configuration, BMC Configuration), IMM2 (System Status, Events, Server Management, IMM Management). Shared core
  (`kbmc/static/commun/noyau.js`) and a generic virtual console with per-family menus.
- Redfish: generic DMTF tree (`kbmc/rf_base.py`) specialised per family: HPE (`Oem.Hpe`, InsertVirtualMedia,
  BootOnNextServerReset, PowerButton, IML / iLO Event Log, account creation and deletion, LicenseService,
  case-insensitive paths, trailing-slash URIs on iLO 5) and Lenovo (`Oem.Lenovo`, VirtualMedia EXT1, Bios/Pending,
  FoD keys, BootToBIOSSetup; reduced tree on IMM2).
- SSH: SMASH CLP for iLO (`</>hpiLO->`, targets `/system1` and `/map1`, `power`, `vm cdrom`, `uid`, `vsp`) and the
  Lenovo CLI for XCC / IMM2 (`system>`, `power`, `vpd`, `readlog`, `rdmount`, `asu`, `pxeboot`, `console 1`); serial
  console of the VM over SSH (`vsp`, `console 1`, ESC ( to leave).
- Administration: solution choice in the wizard (defaults follow the solution), **Ports** page (flow table, one
  diagram per deployment mode, currently opened ports, nftables and generic firewall rules), **About** page
  (version, OVA build, authors, licence, source code archive of the running version — AGPL §13 —, project motto),
  reachable without a session from the banner of every simulated BMC.
- Appliance firewall: the ports opened on the BMC addresses follow the configured ports of each BMC (nftables sets
  `ports_tcp` / `ports_udp` updated by the service); previously fixed to 22/443/623 even when a BMC used other ports.
- Documentation: `docs/ports.md`, `docs/ports.html` and `docs/schemas/ports-*.svg` generated by `tools/docs/ports.py`
  from `kbmc/ports.py`; `tests/test_ports.py` checks them against the code.
- Diagram “BMC ↔ dedicated IP ↔ VM ↔ hypervisor”: boxes in title order, datastore name kept inside its box, the
  one-time boot box linked to the VM; `tests/test_schemas.py` checks that every link touches a box at both ends and
  that every text fits in its box, in French and English (also for the port diagrams).
- Redfish fixes found by crawling every `@odata.id` of the nine solutions (`tests/test_familles.py`): HPE
  BaseNetworkAdapters, BootOptions and `HpeServerBootSettings` (read and PATCH of `PersistentBootConfigOrder`, used
  by iLOrest `bootorder`), `/rest/v1` prefix (iLOrest `virtualmedia`), Lenovo `FoD/Keys/1`, links pruned on IMM2.
  Same boot source names in the HPE BootOptions and boot settings.
- SMASH CLP: every listed target exists (`led1`, `cpu1`, `memory1`, `oemhpe_power1`, `bootsource1..3`, accounts,
  `enetport1` / `lanendpt1`); `tests/test_cli_familles.py` walks the whole tree.
- Web interfaces: power state read again once the vSphere task has finished; IMM2 console banner names IMM2 only.
- One-time boot: `BootSourceOverrideEnabled` stays `Once` (racadm `BootOnce Enabled`) during the simulated POST that
  follows power-on and is consumed at its end, as on a real BMC (previously reported `Disabled` at power-on); iLO
  `PostState` is `InPost` meanwhile; a new override set during the POST is kept for the next boot.
- Administration, Ports page: internal listing of the listening sockets (`ss -H -tulpn`, read only, API
  `GET /api/ports/releve`) compared with the port table (missing expected ports, ports listening outside the table).
  Its first run on the appliance found LLMNR (5355/TCP+UDP) opened by systemd-resolved: LLMNR and mDNS are now
  disabled in the image.
- Test tools: `tools/essais/parcours-famille.py` (iLO / XCC / IMM2 install path in the reproduced interface),
  `tools/essais/iso-debian-auto.sh` (unattended Debian test image), Ansible playbooks `hpe.yml` (hpe.ilo +
  community.general) and `xcc.yml` (community.general.xcc_redfish_command).
- Image: the resolver configuration of the build machine kept by systemd-resolved
  (`/etc/.resolv.conf.systemd-resolved.bak`) is removed; `tools/essais/vm.py` takes its scope (host, datastore,
  port group, VM name prefix) from environment variables.

## 0.1.0 — 2026-12-25

First version (MVP of the study, section 6.2).

- Appliance: Debian 13 OVA (mmdebstrap, EFI), OVF deployment properties, first boot from a configuration file,
  HTTPS administration (French / English, light / dark), local accounts with TOTP, audit.
- vSphere hypervisor with pinned TLS fingerprint and mandatory scope (VM name prefix, hosts, datacenters).
- Wizard: BMC solution → inventory VM → dedicated IP and certificate; dedicated IPs set as aliases (or on a VLAN
  sub-interface) of the out-of-band interface.
- Simulated BMC compatible with iDRAC 9 (PowerEdge R650, R750, R760; firmware 7.x; Basic / Express / Enterprise /
  Datacenter licences): reproduced web interface and virtual console, Redfish with Dell OEM resources, racadm over
  SSH, IPMI over LAN (cipher suites 3 and 17) with SOL.
- Real actions on the VM: power, one-time and persistent boot override, BIOS boot mode, virtual media (HTTP/HTTPS,
  NFS, CIFS, local file from the console) mounted on the VM's CD drive, HTML5 console (WebMKS relay), screenshots,
  SOL through a VM network serial port.
- Redfish query parameters `$expand` and `$select`; Dell OEM resources read by vendor tools (DellAttributes, DellSystem,
  DellVideo, DellControllers, DellSensors, DellSoftwareInventory, PowerSubsystem, ThermalSubsystem). Verified with the
  Dell iDRAC-Redfish-Scripting scripts, Ansible `community.general` 14.1 and `dellemc.openmanage` 11.0, racadm over
  SSH and ipmitool 1.8.19.
- One-time boot: the persistent boot order is restored 45 s after power-on, once the VM firmware has read it.
- Request log with unimplemented requests flagged and summarised.
- Single configuration file `kbmc-config` v1 (YAML / JSON), JSON Schema generated from the validation model,
  encrypted secrets (scrypt → AES-256-GCM), export / preview / apply.
- Diagrams generated by `tools/docs/schemas.py`, live diagrams in the administration interface.
- French and English, light and dark themes in every web interface: browser language and system theme at first visit
  (applied before rendering), remembered Auto / Light / Dark and FR / EN selectors, live system-theme tracking;
  English source texts of the simulated BMC interface with a French dictionary (`kbmc/static/bmc/fr.json`);
  appliance error messages in the caller's language (`kbmc/messages.py`), always in English in Redfish, racadm and
  IPMI answers; automatic check `tools/i18n-check.py` (run by the tests).
- Administration API: a missing or malformed field of a configuration object is answered with HTTP 400 and a readable
  message instead of an internal error; the Service Tag of a new simulated BMC is drawn at random when not given.
- Virtual console: the relay to the host's WebMKS service no longer sends WebSocket pings (left unanswered by the host,
  they closed the console after about 20 seconds).
- Web interfaces: no inline style attributes (blocked by the Content Security Policy); progress bars sized by script.
