// kbmc — interface web d'une BMC simulée compatible IMM2 (Integrated Management Module II, serveurs System x).
// Organisation des menus, parcours et noms de champs conformes à la documentation publique de l'interface IMM2 ;
// code, textes d'aide et visuels propres à kbmc. Le Redfish d'IMM2 est réduit : média distant, démarrage unique,
// journaux et matériel passent par les points d'accès /kbmc/ui/api de la BMC.

import { $, esc, t, api, get, etatUi, message, action, cv, sante, alim, octets, date, mono, ouvrirConsole,
  suivre, barres, blocMedia, rendre, demarrer, etat } from '/static/commun/noyau.js';

const SYS = '/redfish/v1/Systems/1', MGR = '/redfish/v1/Managers/1', CHS = '/redfish/v1/Chassis/1';
const I = () => etat.INFO;
const PAGES = {};
const ui = (m, p, c) => api(m, `/kbmc/ui/api/${p}`, c);

const MENUS = [
  ['System Status', [['system-status', 'System Status']]],
  ['Events', [['events/log', 'Event Log'], ['events/audit', 'Audit Log']]],
  ['Server Management', [['server/firmware', 'Server Firmware'], ['server/remote-control', 'Remote Control'],
    ['server/properties', 'Server Properties'], ['server/power', 'Server Power Actions'], ['server/disks', 'Disks'],
    ['server/memory', 'Memory'], ['server/processors', 'Processors'], ['server/boot', 'PXE Network Boot']]],
  ['IMM Management', [['imm/properties', 'IMM Properties'], ['imm/users', 'Users'], ['imm/network', 'Network'],
    ['imm/security', 'Security'], ['imm/activation', 'Activation Key Management']]],
];

// ------------------------------------------------------------------ System Status
PAGES['system-status'] = async () => {
  const [s, th] = await Promise.all([get(SYS), get(`${CHS}/Thermal`)]);
  $('#page').innerHTML = `<h1>${esc(s.Model)}</h1>
  <div class="tuiles">${[['System Status', sante('OK')], ['Power', alim(s.PowerState)], ['System State', esc(s.Oem?.Lenovo?.SystemStatus || '')],
    ['Ambient Temperature', `${th.Temperatures[0].ReadingCelsius} °C`]].map(([n, v]) => `<div class="tuile"><div class="n">${esc(t(n))}</div><div class="v">${v}</div></div>`).join('')}</div>
  <div class="grille"><div class="carte"><h2>System Information</h2>${cv([['Name', esc(s.Model)], ['Machine Type', esc(s.SKU)],
    ['Serial Number', esc(s.SerialNumber)], ['UUID', mono(s.UUID)], ['IMM Host Name', esc(I().nom)], ['IMM IP Address', esc(I().ip)],
    ['Linked virtual machine (kbmc)', esc(I().vm)]])}</div>
  <div class="carte"><h2>Hardware Health</h2><table>${['Processors', 'Memory', 'Local Storage', 'Power Modules', 'Cooling Devices', 'System Board'].map(n => `<tr><th>${esc(t(n))}</th><td>${sante('OK')}</td></tr>`).join('')}</table></div></div>`;
};

// ------------------------------------------------------------------ Events
const journal = (titre, type) => async () => {
  const e = await get(`/kbmc/ui/api/journal?type=${type}`);
  $('#page').innerHTML = `<h1>${esc(t(titre))}</h1><div class="carte"><table><tr><th>Severity</th><th>Source</th><th>Date</th><th>Event ID</th><th>Message</th></tr>
    ${e.map(x => `<tr><td>${x.severite === 'Informational' ? `<span class="etat-ok">${t('Informational')}</span>` : `<span class="etat-warn">${esc(x.severite)}</span>`}</td><td>${type === 'lc' ? 'IMM' : t('System')}</td><td>${date(x.date)}</td><td class="mono">${esc(x.msgid)}</td><td data-brut>${esc(x.message)}</td></tr>`).join('') || `<tr><td colspan="5" class="attente">${t('No entries')}</td></tr>`}</table></div>`;
};
PAGES['events/log'] = journal('Event Log', 'sel');
PAGES['events/audit'] = journal('Audit Log', 'lc');

// ------------------------------------------------------------------ Server Management
PAGES['server/firmware'] = async () => {
  const fw = await get('/redfish/v1/UpdateService/FirmwareInventory');
  const c = await Promise.all(fw.Members.map(x => get(x['@odata.id'])));
  $('#page').innerHTML = `<h1>Server Firmware</h1><div class="carte"><table><tr><th>Firmware Type</th><th>Version</th></tr>
    ${c.map(x => `<tr><td>${esc(x.Name)}</td><td>${esc(x.Version)}</td></tr>`).join('')}</table>
    <div class="message">Firmware updates are not simulated: the component versions are set in the kbmc appliance (BMC definition).</div></div>`;
};
PAGES['server/remote-control'] = async () => {
  const st = await etatUi();
  const e = st.vmedia?.['1'] || {};
  const pris = e.inserted;
  $('#page').innerHTML = `<h1>Remote Control</h1>
  <div class="carte"><h2>Start Remote Control</h2><p>${t('Opens the console of the linked VM ({0}) in a new window.', esc(I().vm))}</p>
    <div class="actions"><button id="b-c">Start remote control in multi-user mode</button></div></div>
  <div class="carte"><h2>Remote Disk</h2>${blocMedia(e, { etat: 'Status', image: 'Image location', connecte: 'Mounted', libre: 'Not mounted' })}
    <label for="img">Image location</label><input id="img" size="60" ${pris ? 'disabled' : ''} title="http://server/path/image.iso · nfs://server/path/image.iso · //server/share/image.iso">
    <div class="ligne-champs"><div><label for="usr">User Name</label><input id="usr" ${pris ? 'disabled' : ''}></div>
      <div><label for="pwd">Password</label><input id="pwd" type="password" ${pris ? 'disabled' : ''}></div></div>
    <div class="actions"><button id="b-mnt" ${pris ? 'disabled' : ''}>Mount</button><button class="second" id="b-um" ${pris ? '' : 'disabled'}>Unmount All</button></div></div>`;
  $('#b-c').onclick = ouvrirConsole;
  $('#b-mnt').onclick = async () => {
    const u = $('#img').value.trim();
    if (!u) return message(t('The image location is required.'), 'erreur');
    await action(() => ui('POST', 'media', { emplacement: '1', image: u, utilisateur: $('#usr').value.trim(), mdp: $('#pwd').value }), t('Mounting started.'));
    suivre('remote-control');
  };
  $('#b-um').onclick = async () => { await action(() => ui('POST', 'media', { emplacement: '1', action: 'ejecter' }), t('Media unmounted.')); rendre(); };
  barres();
  if (['telechargement', 'depot', 'montage'].includes(e.etat)) suivre('remote-control');
};
PAGES['server/properties'] = async () => {
  const s = await get(SYS);
  $('#page').innerHTML = `<h1>Server Properties</h1><div class="carte"><h2>General Settings</h2>${cv([['Server Name', esc(s.Model)],
    ['Machine Type / Model', esc(s.SKU)], ['Serial Number', esc(s.SerialNumber)], ['UEFI Version', esc(s.BiosVersion)],
    ['Location LED', s.IndicatorLED === 'Lit' ? t('On') : t('Off')]])}
    <div class="actions"><button class="second" id="b-led">${s.IndicatorLED === 'Lit' ? 'Turn Off Location LED' : 'Turn On Location LED'}</button></div></div>`;
  $('#b-led').onclick = () => action(() => api('PATCH', SYS, { IndicatorLED: s.IndicatorLED === 'Lit' ? 'Off' : 'Lit' })).then(rendre);
};
const ACTIONS = [['On', 'Power on server immediately'], ['GracefulShutdown', 'Shut down OS and then power off server'],
  ['ForceOff', 'Power off server immediately'], ['GracefulRestart', 'Shut down OS and then restart server'],
  ['ForceRestart', 'Restart the server immediately']];
PAGES['server/power'] = async () => {
  const s = await get(SYS);
  $('#page').innerHTML = `<h1>Server Power Actions</h1><div class="carte">${cv([['Power State', alim(s.PowerState)]])}
    <label for="act">Actions</label><select id="act">${ACTIONS.map(([k, n]) => `<option value="${k}">${esc(n)}</option>`).join('')}</select>
    <div class="actions"><button id="b-go">Perform action</button></div></div>`;
  $('#b-go').onclick = async () => {
    const o = $('#act').selectedOptions[0];
    if (o.value !== 'On' && !confirm(`${o.textContent} ?`)) return;
    await action(() => ui('POST', 'alimentation', { type: o.value }), t('{0}: operation successful.', o.textContent));
    setTimeout(rendre, 1500); setTimeout(rendre, 6000);
  };
};
PAGES['server/disks'] = async () => {
  const b = await get('/kbmc/ui/api/bmc');
  $('#page').innerHTML = `<h1>Disks</h1><div class="carte"><table><tr><th>Name</th><th>Capacity</th><th>Status</th></tr>
    ${b.disques.map((d, i) => `<tr><td>${t('Drive {0}', i)}</td><td>${octets(d.octets)}</td><td>${sante('OK')}</td></tr>`).join('') || `<tr><td colspan="3" class="attente">${t('No entries')}</td></tr>`}</table></div>`;
};
PAGES['server/memory'] = async () => {
  const b = await get('/kbmc/ui/api/bmc');
  $('#page').innerHTML = `<h1>Memory</h1><div class="carte">${cv([['Total Memory', `${Math.round((b.materiel.memoire_mo || 0) / 1024)} GB`], ['Status', sante('OK')]])}</div>`;
};
PAGES['server/processors'] = async () => {
  const b = await get('/kbmc/ui/api/bmc');
  const m = b.materiel;
  const n = Math.max(1, Math.floor((m.vcpu || 1) / Math.max(1, m.coeurs_par_socket || 1)));
  $('#page').innerHTML = `<h1>Processors</h1><div class="carte"><table><tr><th>Name</th><th>Cores</th><th>Status</th></tr>
    ${Array.from({ length: n }, (_, i) => `<tr><td>CPU ${i + 1}</td><td>${m.coeurs_par_socket}</td><td>${sante('OK')}</td></tr>`).join('')}</table></div>`;
};
const UNE_FOIS = [['None', 'No one-time boot'], ['Pxe', 'PXE Network Boot'], ['Cd', 'CD/DVD Rom'], ['Hdd', 'Hard Disk 0'], ['BiosSetup', 'F1 Setup']];
PAGES['server/boot'] = async () => {
  const st = await etatUi();
  const b = st.boot || {};
  const courant = b.enabled === 'Disabled' ? 'None' : b.target;
  $('#page').innerHTML = `<h1>PXE Network Boot and One-Time Boot</h1><div class="carte">
    <label for="otb">Next restart only</label><select id="otb">${UNE_FOIS.map(([k, n]) => `<option value="${k}" ${k === courant ? 'selected' : ''}>${esc(n)}</option>`).join('')}</select>
    <div class="actions"><button id="b-otb">Save</button></div></div>`;
  $('#b-otb').onclick = async () => { await action(() => ui('POST', 'demarrage', { cible: $('#otb').value, active: 'Once' }), t('One-time boot option applied.')); rendre(); };
};

// ------------------------------------------------------------------ IMM Management
PAGES['imm/properties'] = async () => {
  const m = await get(MGR);
  $('#page').innerHTML = `<h1>IMM Properties</h1><div class="carte">${cv([['Firmware', esc(m.FirmwareVersion)], ['Model', esc(m.Model)],
    ['Date and Time', date(m.DateTime)], ['Simulated by', t('kbmc {0} — linked VM {1}', esc(I().kbmc), esc(I().vm))]])}</div>`;
};
PAGES['imm/users'] = async () => {
  const b = await get('/kbmc/ui/api/bmc');
  $('#page').innerHTML = `<h1>User Accounts</h1><div class="carte"><table><tr><th>Login ID</th><th>User Name</th><th>Access</th><th>Enabled</th></tr>
    ${b.comptes.map(x => `<tr><td>${x.slot}</td><td>${esc(x.utilisateur)}</td><td>${esc(x.role)}</td><td>${x.actif ? t('Yes') : t('No')}</td></tr>`).join('')}</table>
    <div class="message">Accounts of this simulated BMC are managed in the kbmc appliance, by Redfish or with the users command of the CLI.</div></div>`;
};
PAGES['imm/network'] = async () => {
  const [n, p] = await Promise.all([get(`${MGR}/EthernetInterfaces/1`), get(`${MGR}/NetworkProtocol`)]);
  const ip = n.IPv4Addresses[0] || {};
  $('#page').innerHTML = `<h1>Network Protocol Properties</h1><div class="grille">
    <div class="carte"><h2>Ethernet</h2>${cv([['Host Name', esc(n.HostName)], ['MAC Address', mono(n.MACAddress)], ['IP Address', esc(ip.Address)],
      ['Subnet Mask', esc(ip.SubnetMask)], ['Gateway Address', esc(ip.Gateway)]])}
      <div class="message">The address of this simulated BMC is its dedicated IP, assigned in the kbmc appliance.</div></div>
    <div class="carte"><h2>Port Assignments</h2>${cv([['HTTPS', String(p.HTTPS.Port)], ['SSH Legacy CLI', String(p.SSH.Port)],
      ['IPMI', String(p.IPMI.Port)], ['Remote Presence', String(p.KVMIP.Port)]])}</div></div>`;
};
PAGES['imm/security'] = async () => {
  const c = await get('/kbmc/ui/api/certificat');
  $('#page').innerHTML = `<h1>HTTPS Server Certificate Management</h1><div class="carte">${cv([['Subject', esc(c.sujet)], ['Issuer', esc(c.emetteur)],
    ['Valid From', date(c.debut)], ['Valid To', date(c.fin)], ['SHA-256 Fingerprint', mono(c.empreinte_sha256)]])}
    <div class="actions"><button class="second" id="b-regen">Generate New Self-Signed Certificate</button></div></div>`;
  $('#b-regen').onclick = () => action(() => api('POST', '/kbmc/ui/api/certificat', { action: 'regenerer' }), t('New certificate generated.'));
};
PAGES['imm/activation'] = async () => {
  $('#page').innerHTML = `<h1>Activation Key Management</h1><div class="carte">${cv([['Current license', esc(I().licence)]])}
    <div class="message">The license level of a simulated BMC is chosen in the kbmc appliance; the remote disk and remote control require the Advanced level.</div></div>`;
};

demarrer({
  menus: MENUS, pages: PAGES, accueil: 'system-status', disposition: 'barre',
  titre: i => i.produit, titreConnexion: i => i.produit, libelleSerie: 'Serial Number', libelleUtilisateur: 'User name',
  boutonConsole: 'Remote Control', boutonDeconnexion: 'Log Out',
});
