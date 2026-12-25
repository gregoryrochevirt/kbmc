// kbmc — interface web d'une BMC simulée compatible Lenovo XClarity Controller (XCC, XCC2). Organisation des menus,
// parcours et noms de champs conformes à la documentation publique de l'interface XCC ; code, textes d'aide et
// visuels propres à kbmc. Données : service Redfish de la BMC (extensions Oem.Lenovo), jeton X-Auth-Token.

import { $, esc, t, api, get, membres, etatUi, message, action, cv, sante, alim, octets, date, mono, ouvrirConsole,
  suivre, barres, blocMedia, onglets, rendre, demarrer, etat, menuAlimentation, brancherAlimentation } from '/static/commun/noyau.js';

const SYS = '/redfish/v1/Systems/1', MGR = '/redfish/v1/Managers/1', CHS = '/redfish/v1/Chassis/1';
const I = () => etat.INFO;
const PAGES = {};

const MENUS = [['', [['home', 'Home'], ['events', 'Events'], ['inventory', 'Inventory'], ['utilization', 'Utilization'],
  ['storage', 'Storage'], ['remote-console', 'Remote Console'], ['firmware-update', 'Firmware Update'],
  ['server-configuration', 'Server Configuration'], ['bmc-configuration', 'BMC Configuration']]]];
const T_EV = [['events', 'Event Log'], ['events/audit', 'Audit Log']];
const T_SRV = [['server-configuration', 'Boot Options'], ['server-configuration/bios', 'System Setup Settings'],
  ['server-configuration/power-policy', 'Power Policy']];
const T_BMC = [['bmc-configuration', 'User/LDAP'], ['bmc-configuration/network', 'Network'], ['bmc-configuration/license', 'License'],
  ['bmc-configuration/security', 'Security']];

const POUVOIR = [['On', 'Power On Server'], ['GracefulShutdown', 'Power Off Server Normally'], ['ForceOff', 'Power Off Server Immediately'],
  ['GracefulRestart', 'Restart Server Normally'], ['ForceRestart', 'Restart Server Immediately'], ['Setup', 'Boot Server to System Setup'],
  ['Nmi', 'Trigger Non-maskable Interrupt (NMI)']];
const envoyer = typ => typ === 'Setup'
  ? api('POST', `${SYS}/Actions/Oem/LenovoComputerSystem.BootToBIOSSetup`, {})
  : api('POST', `${SYS}/Actions/ComputerSystem.Reset`, { ResetType: typ });

// ------------------------------------------------------------------ Home
PAGES['home'] = async () => {
  const [s, m, ev] = await Promise.all([get(SYS), get(MGR), get(`${SYS}/LogServices/PlatformLog/Entries`)]);
  $('#page').innerHTML = `<h1>Health Summary</h1>
  <div class="actions mb14">${menuAlimentation('alim', t('Power Action'), POUVOIR.map(([k, n]) => [k, t(n)]))}
    <button class="second" id="b-loc">${s.LocationIndicatorActive ? 'Turn Off Location LED' : 'Turn On Location LED'}</button></div>
  <div class="tuiles">${['CPU', 'Memory', 'Local Storage', 'PCI Adapters', 'Power Supply', 'Fan', 'System Board', 'Other'].map(n => `<div class="tuile"><div class="n">${esc(t(n))}</div><div class="v">${sante('OK')}</div></div>`).join('')}</div>
  <div class="grille">
    <div class="carte"><h2>System Information and Settings</h2>${cv([['Machine Name', esc(s.Name)], ['Machine Type/Model', esc(s.Model)],
      ['Serial Number', esc(s.SerialNumber)], ['Power State', alim(s.PowerState)], ['System State', esc(s.Oem?.Lenovo?.SystemStatus || '')],
      ['BMC Hostname', esc(I().nom)], ['BMC IP Address', esc(I().ip)], ['BMC Version', esc(m.FirmwareVersion)], ['UEFI Version', esc(s.BiosVersion)],
      ['BMC License', esc(I().licence)], ['Linked virtual machine (kbmc)', esc(I().vm)]])}</div>
    <div class="carte"><h2>Remote Console Preview</h2>
      <div class="apercu" id="apercu">${s.PowerState === 'On' ? '<span class="attente">Loading preview…</span>' : 'Server is powered off'}</div>
      <div class="actions"><button id="b-rc">Launch Remote Console</button></div></div>
    <div class="carte"><h2>Active System Events</h2><table><tr><th>Severity</th><th>Date</th><th>Message</th></tr>
      ${(ev.Members || []).filter(e => e.Severity !== 'OK').slice(0, 6).map(e => `<tr><td><span class="etat-warn">${esc(e.Severity)}</span></td><td>${date(e.Created)}</td><td data-brut>${esc(e.Message)}</td></tr>`).join('') || `<tr><td colspan="3" class="attente">${t('No active events')}</td></tr>`}</table></div>
  </div>`;
  brancherAlimentation('alim', envoyer);
  $('#b-rc').onclick = ouvrirConsole;
  $('#b-loc').onclick = () => action(() => api('PATCH', SYS, { LocationIndicatorActive: !s.LocationIndicatorActive })).then(rendre);
  if (s.PowerState === 'On') {
    const x = await fetch('/kbmc/ui/api/capture', { headers: { 'X-Auth-Token': etat.jeton } });
    if (x.ok) $('#apercu').innerHTML = `<img alt="Remote console preview" src="${URL.createObjectURL(await x.blob())}">`;
    else $('#apercu').textContent = t('Preview unavailable');
  }
};

// ------------------------------------------------------------------ Events
const journal = (titre, base, nom) => async r => {
  const e = await get(`${base}/LogServices/${nom}/Entries`);
  $('#page').innerHTML = `${onglets(T_EV, r)}<h1>${esc(t(titre))}</h1><div class="carte">
    <div class="actions mb10"><button class="second" id="b-clr">Clear Logs</button></div>
    <table><tr><th>Severity</th><th>Source</th><th>Event ID</th><th>Message</th><th>Date</th></tr>
    ${(e.Members || []).map(x => `<tr><td>${x.Severity === 'OK' ? `<span class="etat-ok">${t('Informational')}</span>` : `<span class="etat-warn">${esc(x.Severity)}</span>`}</td><td>${nom === 'AuditLog' ? 'BMC' : t('System')}</td><td class="mono">${esc(x.MessageId)}</td><td data-brut>${esc(x.Message)}</td><td>${date(x.Created)}</td></tr>`).join('') || `<tr><td colspan="5" class="attente">${t('No entries')}</td></tr>`}</table></div>`;
  $('#b-clr').onclick = async () => { if (confirm(t('Clear the log?'))) { await action(() => api('POST', `${base}/LogServices/${nom}/Actions/LogService.ClearLog`, {}), t('Log cleared.')); rendre(); } };
};
PAGES['events'] = journal('Event Log', SYS, 'PlatformLog');
PAGES['events/audit'] = journal('Audit Log', MGR, 'AuditLog');

// ------------------------------------------------------------------ Inventory, Utilization, Storage
PAGES['inventory'] = async () => {
  const [s, cpu, dimm, nic] = await Promise.all([get(SYS), membres(`${SYS}/Processors`), membres(`${SYS}/Memory`), membres(`${SYS}/EthernetInterfaces`)]);
  $('#page').innerHTML = `<h1>Inventory</h1>
  <div class="carte"><h2>CPU</h2><table><tr><th>Name</th><th>Model</th><th>Cores</th><th>Status</th></tr>
    ${cpu.map(x => `<tr><td>${esc(x.Socket)}</td><td>${esc(x.Model)}</td><td>${x.TotalCores}</td><td>${sante(x.Status.Health)}</td></tr>`).join('')}</table></div>
  <div class="carte"><h2>Memory</h2><p>${t('Total: {0} GB', s.MemorySummary.TotalSystemMemoryGiB)}</p><table><tr><th>Name</th><th>Capacity</th><th>Type</th><th>Speed</th><th>Status</th></tr>
    ${dimm.map(x => `<tr><td>${esc(x.DeviceLocator)}</td><td>${Math.round(x.CapacityMiB / 1024)} GB</td><td>${esc(x.MemoryDeviceType)}</td><td>${x.OperatingSpeedMhz} MT/s</td><td>${sante(x.Status.Health)}</td></tr>`).join('')}</table></div>
  <div class="carte"><h2>PCI Adapters</h2><table><tr><th>Port</th><th>Name</th><th>MAC Address</th><th>Link</th></tr>
    ${nic.map(x => `<tr><td>${esc(x.Id)}</td><td>${esc(x.Name)}</td><td class="mono">${esc(x.MACAddress)}</td><td>${x.LinkStatus === 'LinkUp' ? `<span class="etat-ok">${t('Link Up')}</span>` : `<span class="etat-warn">${t('Link Down')}</span>`}</td></tr>`).join('')}</table></div>`;
};
PAGES['utilization'] = async () => {
  const [th, pw] = await Promise.all([get(`${CHS}/Thermal`), get(`${CHS}/Power`)]);
  $('#page').innerHTML = `<h1>Utilization</h1><div class="grille">
    <div class="carte"><h2>Temperature</h2><table>${th.Temperatures.map(x => `<tr><th>${esc(x.Name)}</th><td>${x.ReadingCelsius} °C</td></tr>`).join('')}</table></div>
    <div class="carte"><h2>Fan Speed (% of max)</h2><table>${th.Fans.map(x => `<tr><th>${esc(x.Name)}</th><td>${x.Reading} %</td></tr>`).join('')}</table></div>
    <div class="carte"><h2>Power</h2>${cv([['System Input Power', `${pw.PowerControl[0].PowerConsumedWatts} W`], ['Power Supplies', String(pw.PowerSupplies.length)]])}</div></div>`;
};
PAGES['storage'] = async () => {
  const st = (await membres(`${SYS}/Storage`))[0];
  const d = await Promise.all(st.Drives.map(x => get(x['@odata.id'])));
  $('#page').innerHTML = `<h1>Storage Detail</h1><div class="carte"><h2>${esc(st.Name)}</h2><table><tr><th>Drive</th><th>Capacity</th><th>Media</th><th>Interface</th><th>Serial Number</th><th>Status</th></tr>
    ${d.map(x => `<tr><td>${esc(x.Name)}</td><td>${octets(x.CapacityBytes)}</td><td>${esc(x.MediaType)}</td><td>${esc(x.Protocol)}</td><td class="mono">${esc(x.SerialNumber)}</td><td>${sante(x.Status.Health)}</td></tr>`).join('')}</table></div>`;
};

// ------------------------------------------------------------------ Remote Console (et montage de médias)
PAGES['remote-console'] = async () => {
  const [ext, st] = await Promise.all([get(`${MGR}/VirtualMedia/EXT1`), etatUi()]);
  const e = st.vmedia?.['1'] || {};
  $('#page').innerHTML = `<h1>Remote Console</h1>
  <div class="carte"><h2>Remote Console</h2><p>${t('Opens the console of the linked VM ({0}) in a new window.', esc(I().vm))}</p>
    <div class="actions"><button id="b-c">Launch Remote Console</button></div></div>
  <div class="carte"><h2>Mount Remote Media</h2>${blocMedia(e, { etat: 'Status', image: 'URI', connecte: 'Mounted', libre: 'Not mounted' })}
    <label for="uri">URI</label><input id="uri" size="60" ${ext.Inserted ? 'disabled' : ''} title="https://server/path/image.iso · nfs://server/path/image.iso · //server/share/image.iso">
    <div class="ligne-champs"><div><label for="usr">User Name</label><input id="usr" ${ext.Inserted ? 'disabled' : ''}></div>
      <div><label for="pwd">Password</label><input id="pwd" type="password" ${ext.Inserted ? 'disabled' : ''}></div></div>
    <div class="actions"><button id="b-mnt" ${ext.Inserted ? 'disabled' : ''}>Mount</button><button class="second" id="b-um" ${ext.Inserted ? '' : 'disabled'}>Unmount</button></div></div>`;
  $('#b-c').onclick = ouvrirConsole;
  $('#b-mnt').onclick = async () => {
    const u = $('#uri').value.trim();
    if (!u) return message(t('The media URI is required.'), 'erreur');
    await action(() => api('POST', `${MGR}/VirtualMedia/EXT1/Actions/VirtualMedia.InsertMedia`,
      { Image: u, UserName: $('#usr').value.trim() || undefined, Password: $('#pwd').value || undefined, Inserted: true, WriteProtected: true }), t('Mounting started.'));
    suivre('remote-console');
  };
  $('#b-um').onclick = async () => { await action(() => api('POST', `${MGR}/VirtualMedia/EXT1/Actions/VirtualMedia.EjectMedia`, {}), t('Media unmounted.')); rendre(); };
  barres();
  if (['telechargement', 'depot', 'montage'].includes(e.etat)) suivre('remote-console');
};

// ------------------------------------------------------------------ Firmware Update
PAGES['firmware-update'] = async () => {
  const c = await membres('/redfish/v1/UpdateService/FirmwareInventory');
  $('#page').innerHTML = `<h1>Firmware Update</h1><div class="carte"><table><tr><th>Type</th><th>Version</th></tr>
    ${c.map(x => `<tr><td>${esc(x.Name)}</td><td>${esc(x.Version)}</td></tr>`).join('')}</table>
    <div class="message">Firmware updates are not simulated: the component versions are set in the kbmc appliance (BMC definition).</div></div>`;
};

// ------------------------------------------------------------------ Server Configuration
const UNE_FOIS = [['None', 'Do not boot from a one-time selection'], ['Pxe', 'PXE Network'], ['Cd', 'CD/DVD Rom'],
  ['Hdd', 'Hard Disk'], ['Usb', 'USB Storage'], ['BiosSetup', 'BIOS Setup']];
PAGES['server-configuration'] = async r => {
  const s = await get(SYS);
  const b = s.Boot;
  const opt = await membres(`${SYS}/BootOptions`);
  const courant = b.BootSourceOverrideEnabled === 'Disabled' ? 'None' : b.BootSourceOverrideTarget;
  $('#page').innerHTML = `${onglets(T_SRV, r)}<h1>Boot Options</h1>
  <div class="carte"><h2>System Boot Mode</h2>${cv([['Boot Mode', esc(b.BootSourceOverrideMode === 'UEFI' ? t('UEFI Boot') : t('Legacy Boot'))]])}</div>
  <div class="carte"><h2>One-time Boot</h2><select id="otb">${UNE_FOIS.map(([k, n]) => `<option value="${k}" ${k === courant ? 'selected' : ''}>${esc(n)}</option>`).join('')}</select>
    <div class="actions"><button id="b-otb">Apply</button></div></div>
  <div class="carte"><h2>Boot Order</h2><table>${opt.map((x, i) => `<tr><td>${i + 1}</td><td>${esc(x.DisplayName)}</td></tr>`).join('')}</table></div>`;
  $('#b-otb').onclick = async () => {
    const v = $('#otb').value;
    await action(() => api('PATCH', SYS, { Boot: { BootSourceOverrideTarget: v, BootSourceOverrideEnabled: v === 'None' ? 'Disabled' : 'Once' } }), t('One-time boot option applied.'));
    rendre();
  };
};
PAGES['server-configuration/bios'] = async r => {
  const [b, att, reg] = await Promise.all([get(`${SYS}/Bios`), get(`${SYS}/Bios/Pending`), get('/redfish/v1/Registries/BiosAttributeRegistry.1.0.0')]);
  const attente = att.Attributes || {};
  const groupes = {};
  reg.RegistryEntries.Attributes.forEach(x => (groupes[x.MenuPath.slice(2)] ||= []).push(x));
  const noms = Object.fromEntries(reg.RegistryEntries.Menus.map(m => [m.MenuName, m.DisplayName]));
  const champ = x => {
    const cur = b.Attributes[x.AttributeName], v = attente[x.AttributeName] ?? cur;
    if (x.ReadOnly || !x.Value) return `<td>${esc(cur)}</td>`;
    return `<td><select data-attr="${esc(x.AttributeName)}">${x.Value.map(o => `<option ${o.ValueName === v ? 'selected' : ''}>${esc(o.ValueName)}</option>`).join('')}</select>
      ${v !== cur ? `<span class="etat-warn"> ${t('pending (current: {0})', esc(cur))}</span>` : ''}</td>`;
  };
  $('#page').innerHTML = `${onglets(T_SRV, r)}<h1>System Setup Settings</h1>
  ${Object.entries(groupes).map(([g, l]) => `<div class="carte"><h2>${esc(t(noms[g] || g))}</h2><table class="cv">${l.map(x => `<tr><th>${esc(t(x.DisplayName))}</th>${champ(x)}</tr>`).join('')}</table></div>`).join('')}
  <div class="carte"><div class="message">Changes take effect at the next restart of the server.</div><div class="actions"><button id="b-ap">Apply</button></div></div>`;
  $('#b-ap').onclick = async () => {
    const ch = {};
    document.querySelectorAll('[data-attr]').forEach(e => { const k = e.dataset.attr; if (e.value !== (attente[k] ?? b.Attributes[k])) ch[k] = e.value; });
    if (!Object.keys(ch).length) return message(t('No changes.'));
    await action(() => api('PATCH', `${SYS}/Bios/Pending`, { Attributes: ch }), t('Settings saved; they are applied at the next restart.'));
    rendre();
  };
};
PAGES['server-configuration/power-policy'] = async r => {
  const s = await get(SYS);
  $('#page').innerHTML = `${onglets(T_SRV, r)}<h1>Power Policy</h1><div class="carte">${cv([['Power Restore Policy', t('Restore')],
    ['Power State', alim(s.PowerState)]])}</div>`;
};

// ------------------------------------------------------------------ BMC Configuration
PAGES['bmc-configuration'] = async r => {
  const c = (await membres('/redfish/v1/AccountService/Accounts'));
  $('#page').innerHTML = `${onglets(T_BMC, r)}<h1>Local Accounts</h1><div class="carte"><table>
    <tr><th>ID</th><th>User Name</th><th>Role</th><th>Enabled</th><th></th></tr>
    ${c.map(x => `<tr><td>${x.Id}</td><td>${esc(x.UserName)}</td><td>${x.UserName ? esc(x.RoleId) : ''}</td><td>${x.UserName ? (x.Enabled ? t('Yes') : t('No')) : ''}</td><td><button class="second" data-edit="${x.Id}">${x.UserName ? 'Edit' : 'Create'}</button></td></tr>`).join('')}</table></div>
  <dialog id="dlg"><form method="dialog"><h2 id="dlg-t"></h2>
    <label>User Name</label><input id="un" maxlength="16">
    <label>New Password</label><input id="pw" type="password" autocomplete="new-password">
    <label>Confirm Password</label><input id="pw2" type="password" autocomplete="new-password">
    <label>Role</label><select id="ro"><option value="Administrator">Administrator</option><option value="Operator">Operator</option><option value="ReadOnly">Read Only</option></select>
    <div class="actions"><button value="ok">Save</button><button class="second" value="annuler" formnovalidate>Cancel</button>
      <button class="danger" value="suppr" formnovalidate>Delete</button></div></form></dialog>`;
  document.querySelectorAll('[data-edit]').forEach(b => b.onclick = () => {
    const x = c.find(y => y.Id === b.dataset.edit);
    $('#dlg-t').textContent = t('User {0}', x.Id);
    $('#un').value = x.UserName; $('#pw').value = $('#pw2').value = '';
    $('#ro').value = x.UserName ? x.RoleId : 'ReadOnly';
    const dlg = $('#dlg');
    dlg.onclose = async () => {
      if (dlg.returnValue === 'suppr') { if (confirm(t('Delete this user?'))) await action(() => api('PATCH', x['@odata.id'], { UserName: '' }), t('User deleted.')); return rendre(); }
      if (dlg.returnValue !== 'ok') return;
      if ($('#pw').value !== $('#pw2').value) return message(t('Passwords do not match.'), 'erreur');
      const corps = { UserName: $('#un').value.trim(), RoleId: $('#ro').value, Enabled: true };
      if ($('#pw').value) corps.Password = $('#pw').value;
      await action(() => api('PATCH', x['@odata.id'], corps), t('User saved.'));
      rendre();
    };
    dlg.showModal();
  });
};
PAGES['bmc-configuration/network'] = async r => {
  const [n, p] = await Promise.all([get(`${MGR}/EthernetInterfaces/1`), get(`${MGR}/NetworkProtocol`)]);
  const ip = n.IPv4Addresses[0] || {};
  const svc = (nom, o) => [nom, `${o.ProtocolEnabled ? t('Enabled') : t('Disabled')} · ${o.Port}`];
  $('#page').innerHTML = `${onglets(T_BMC, r)}<h1>Network</h1><div class="grille">
    <div class="carte"><h2>Ethernet Configuration</h2>${cv([['Host Name', esc(n.HostName)], ['MAC Address', mono(n.MACAddress)],
      ['IPv4 Address', esc(ip.Address)], ['Network Mask', esc(ip.SubnetMask)], ['Default Gateway', esc(ip.Gateway)], ['Method', t('Use static IP address')]])}
      <div class="message">The address of this simulated BMC is its dedicated IP, assigned in the kbmc appliance.</div></div>
    <div class="carte"><h2>Service Enablement and Port Assignment</h2>${cv([svc('Web over HTTPS', p.HTTPS), svc('CLI over SSH', p.SSH),
      svc('IPMI over LAN', p.IPMI), svc('Remote Presence', p.KVMIP), svc('SNMP Agent', p.SNMP)])}</div></div>`;
};
PAGES['bmc-configuration/license'] = async r => {
  const k = await get(`${MGR}/Oem/Lenovo/FoD/Keys`);
  $('#page').innerHTML = `${onglets(T_BMC, r)}<h1>License</h1><div class="carte">${cv([['Current license', esc(I().licence)]])}
    <table><tr><th>Feature</th><th>Status</th><th>Type</th><th>Expires</th></tr>
    ${(k.Members || []).map(x => `<tr><td>${esc(x.Description)}</td><td>${sante(x.Status.Health)}</td><td>${esc(x.Type)}</td><td>${esc(x.Expires)}</td></tr>`).join('') || `<tr><td colspan="4" class="attente">${t('No activation key installed')}</td></tr>`}</table>
    <div class="message">The license level of a simulated BMC is chosen in the kbmc appliance; remote media and the remote console require the Advanced level or above.</div></div>`;
};
PAGES['bmc-configuration/security'] = async r => {
  const c = await get('/kbmc/ui/api/certificat');
  $('#page').innerHTML = `${onglets(T_BMC, r)}<h1>SSL Certificate Management</h1><div class="carte">${cv([['Subject', esc(c.sujet)],
    ['Issuer', esc(c.emetteur)], ['Valid From', date(c.debut)], ['Valid To', date(c.fin)], ['Serial Number', mono(c.serie)],
    ['SHA-256 Fingerprint', mono(c.empreinte_sha256)]])}
    <div class="actions"><button class="second" id="b-regen">Generate New Self-Signed Certificate</button></div>
    <h2 class="mt20">Import Certificate</h2>
    <label>Certificate (PEM)</label><textarea id="crt" rows="6" cols="70"></textarea>
    <label>Private Key (PEM)</label><textarea id="key" rows="6" cols="70"></textarea>
    <div class="actions"><button id="b-up">Import</button></div></div>`;
  $('#b-regen').onclick = () => action(() => api('POST', '/kbmc/ui/api/certificat', { action: 'regenerer' }), t('New certificate generated.'));
  $('#b-up').onclick = () => action(() => api('POST', '/kbmc/ui/api/certificat', { action: 'importer', certificat: $('#crt').value, cle: $('#key').value }), t('Certificate uploaded.'));
};

demarrer({
  menus: MENUS, pages: PAGES, accueil: 'home', disposition: 'lateral',
  titre: i => i.produit, titreConnexion: i => i.produit, libelleSerie: 'Serial Number', libelleUtilisateur: 'User name',
  boutonConsole: 'Remote Console', boutonDeconnexion: 'Log Out',
});
