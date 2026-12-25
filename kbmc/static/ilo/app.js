// kbmc — interface web d'une BMC simulée compatible iLO 5 / 6 / 7. Organisation des menus, parcours et noms de champs
// conformes à la documentation publique de l'interface iLO ; code, textes d'aide et visuels propres à kbmc.
// Données : service Redfish de la BMC (extensions Oem.Hpe) avec jeton de session X-Auth-Token.

import { $, esc, t, api, get, membres, etatUi, message, action, cv, sante, alim, octets, date, mono, ouvrirConsole,
  suivre, barres, blocMedia, onglets, rendre, demarrer, etat } from '/static/commun/noyau.js';

const SYS = '/redfish/v1/Systems/1', MGR = '/redfish/v1/Managers/1', CHS = '/redfish/v1/Chassis/1';
const I = () => etat.INFO;
const PAGES = {};

const MENUS = [
  ['', [['information', 'Information'], ['system-information', 'System Information'], ['firmware', 'Firmware & OS Software'],
    ['remote-console', 'Remote Console & Media'], ['power-thermal', 'Power & Thermal'], ['network', 'iLO Dedicated Network Port'],
    ['administration', 'Administration'], ['security', 'Security']]],
];
const T_INFO = [['information', 'Overview'], ['information/sessions', 'Session List'], ['information/iel', 'iLO Event Log'],
  ['information/iml', 'Integrated Management Log']];
const T_SYS = [['system-information', 'Summary'], ['system-information/processors', 'Processors'], ['system-information/memory', 'Memory'],
  ['system-information/network', 'Network'], ['system-information/storage', 'Storage']];
const T_RC = [['remote-console', 'Remote Console'], ['remote-console/virtual-media', 'Virtual Media']];
const T_PWR = [['power-thermal', 'Server Power'], ['power-thermal/meter', 'Power Meter'], ['power-thermal/fans', 'Fans'],
  ['power-thermal/temperatures', 'Temperatures']];
const T_ADM = [['administration', 'User Management'], ['administration/boot-order', 'Boot Order'], ['administration/licensing', 'Licensing']];

const BOUTON = [['PushPowerButton', 'Momentary Press'], ['ForceOff', 'Press and Hold'], ['ForceRestart', 'Reset'], ['PowerCycle', 'Cold Boot']];
const envoyerBouton = typ => typ === 'PushPowerButton' || typ === 'ForceOff'
  ? api('POST', `${SYS}/Actions/Oem/Hpe/HpeComputerSystemExt.PowerButton`, { PushType: typ === 'ForceOff' ? 'PressAndHold' : 'Press' })
  : typ === 'PowerCycle' ? api('POST', `${SYS}/Actions/Oem/Hpe/HpeComputerSystemExt.SystemReset`, { ResetType: 'ColdBoot' })
    : api('POST', `${SYS}/Actions/ComputerSystem.Reset`, { ResetType: typ });

// ------------------------------------------------------------------ Information
PAGES['information'] = async r => {
  const [s, m] = await Promise.all([get(SYS), get(MGR)]);
  const h = s.Oem?.Hpe || {};
  $('#page').innerHTML = `${onglets(T_INFO, r)}<h1>Overview</h1><div class="grille">
    <div class="carte"><h2>Information</h2>${cv([['Server Name', esc(s.HostName || '')], ['Product Name', esc(s.Model)],
      ['Product ID', esc(s.SKU)], ['UUID', mono(s.UUID)], ['Server Serial Number', esc(s.SerialNumber)],
      ['System ROM', esc(s.BiosVersion)], ['Redundant System ROM', esc(h.Bios?.Backup?.VersionString || '')],
      ['iLO Hostname', esc(I().nom)], ['iLO IP Address', esc(I().ip)], ['iLO Firmware Version', esc(m.FirmwareVersion)],
      ['License Type', esc(I().licence)], ['Linked virtual machine (kbmc)', esc(I().vm)]])}</div>
    <div class="carte"><h2>Status</h2>${cv([['System Health', sante(s.Status.Health)], ['Server Power', alim(s.PowerState)],
      ['POST State', esc(h.PostState || '')], ['UID Indicator', s.IndicatorLED === 'Lit' ? t('UID ON') : t('UID OFF')],
      ['Trusted Platform Module', esc(s.TrustedModules?.[0]?.Status?.State || '')], ['iLO Date/Time', date(m.DateTime)]])}
      <div class="actions"><button class="second" id="b-uid">${s.IndicatorLED === 'Lit' ? 'Turn UID Off' : 'Turn UID On'}</button></div></div>
    <div class="carte"><h2>Integrated Remote Console</h2>
      <div class="apercu" id="apercu">${s.PowerState === 'On' ? '<span class="attente">Loading preview…</span>' : 'Server is powered off'}</div>
      <div class="actions"><button id="b-irc">HTML5</button></div></div></div>`;
  $('#b-uid').onclick = () => action(() => api('PATCH', SYS, { IndicatorLED: s.IndicatorLED === 'Lit' ? 'Off' : 'Lit' })).then(rendre);
  $('#b-irc').onclick = ouvrirConsole;
  if (s.PowerState === 'On') {
    const x = await fetch('/kbmc/ui/api/capture', { headers: { 'X-Auth-Token': etat.jeton } });
    if (x.ok) $('#apercu').innerHTML = `<img alt="Remote console preview" src="${URL.createObjectURL(await x.blob())}">`;
    else $('#apercu').textContent = t('Preview unavailable');
  }
};
PAGES['information/sessions'] = async r => {
  const l = await membres('/redfish/v1/SessionService/Sessions');
  $('#page').innerHTML = `${onglets(T_INFO, r)}<h1>Session List</h1><div class="carte"><table><tr><th>Session ID</th><th>Login Name</th></tr>
    ${l.map(x => `<tr><td class="mono">${esc(x.Id)}</td><td>${esc(x.UserName)}</td></tr>`).join('')}</table></div>`;
};
const journal = (titre, chemin, effacer) => async r => {
  const e = await get(chemin);
  $('#page').innerHTML = `${onglets(T_INFO, r)}<h1>${esc(t(titre))}</h1><div class="carte">
    <div class="actions mb10"><button class="second" id="b-clr">Clear Log</button></div>
    <table><tr><th>Severity</th><th>Last Update</th><th>Description</th></tr>
    ${(e.Members || []).map(x => `<tr><td>${x.Severity === 'OK' ? `<span class="etat-ok">${t('Informational')}</span>` : `<span class="etat-warn">${esc(x.Severity)}</span>`}</td><td>${date(x.Created)}</td><td data-brut>${esc(x.Message)}</td></tr>`).join('') || `<tr><td colspan="3" class="attente">${t('No entries')}</td></tr>`}</table></div>`;
  $('#b-clr').onclick = async () => { if (confirm(t('Clear the log?'))) { await action(() => api('POST', effacer, {}), t('Log cleared.')); rendre(); } };
};
PAGES['information/iel'] = journal('iLO Event Log', `${MGR}/LogServices/IEL/Entries`, `${MGR}/LogServices/IEL/Actions/LogService.ClearLog`);
PAGES['information/iml'] = journal('Integrated Management Log', `${SYS}/LogServices/IML/Entries`, `${SYS}/LogServices/IML/Actions/LogService.ClearLog`);

// ------------------------------------------------------------------ System Information
PAGES['system-information'] = async r => {
  const [s, th, pw] = await Promise.all([get(SYS), get(`${CHS}/Thermal`), get(`${CHS}/Power`)]);
  $('#page').innerHTML = `${onglets(T_SYS, r)}<h1>Health Summary</h1><div class="carte">${cv([['Fans', sante('OK')],
    ['Fan Redundancy', t('Redundant')], ['Memory', sante('OK')], ['Network', sante('OK')], ['Power Supplies', sante('OK')],
    ['Power Supply Redundancy', t('Redundant')], ['Processors', sante('OK')], ['Storage', sante('OK')], ['Temperatures', sante('OK')],
    ['Server Power', alim(s.PowerState)], ['Fans reported', String(th.Fans.length)], ['Power supplies reported', String(pw.PowerSupplies.length)]])}</div>`;
};
PAGES['system-information/processors'] = async r => {
  const c = await membres(`${SYS}/Processors`);
  const carte = x => {
    const exec = t('{0}/{1} cores; {2} threads', x.TotalEnabledCores, x.TotalCores, x.TotalThreads);
    const l = cv([['Processor Name', esc(x.Model)], ['Processor Status', sante(x.Status.Health)], ['Processor Speed', `${x.MaxSpeedMHz} MHz`],
      ['Execution Technology', exec]]);
    return `<div class="carte"><h2>${esc(x.Socket)}</h2>${l}</div>`;
  };
  $('#page').innerHTML = `${onglets(T_SYS, r)}<h1>Processors</h1>${c.map(carte).join('')}`;
};
PAGES['system-information/memory'] = async r => {
  const [s, d] = await Promise.all([get(SYS), membres(`${SYS}/Memory`)]);
  $('#page').innerHTML = `${onglets(T_SYS, r)}<h1>Memory</h1><div class="carte"><h2>Memory Summary</h2>${cv([['Total System Memory', `${s.MemorySummary.TotalSystemMemoryGiB} GB`]])}</div>
  <div class="carte"><h2>Physical Memory</h2><table><tr><th>Memory Location</th><th>Status</th><th>Size</th><th>Maximum Frequency</th><th>Technology</th><th>Part Number</th></tr>
    ${d.map(x => `<tr><td>${esc(x.DeviceLocator)}</td><td>${sante(x.Status.Health)}</td><td>${Math.round(x.CapacityMiB / 1024)} GB</td><td>${x.OperatingSpeedMhz} MHz</td><td>${esc(x.BaseModuleType)} ${esc(x.MemoryDeviceType)}</td><td class="mono">${esc(x.PartNumber)}</td></tr>`).join('')}</table></div>`;
};
PAGES['system-information/network'] = async r => {
  const n = await membres(`${SYS}/EthernetInterfaces`);
  $('#page').innerHTML = `${onglets(T_SYS, r)}<h1>Network</h1><div class="carte"><h2>Physical Network Adapters</h2><table><tr><th>Port</th><th>Name</th><th>MAC Address</th><th>Status</th></tr>
    ${n.map(x => `<tr><td>${esc(x.Id)}</td><td>${esc(x.Name)}</td><td class="mono">${esc(x.MACAddress)}</td><td>${x.LinkStatus === 'LinkUp' ? `<span class="etat-ok">${t('Link Up')}</span>` : `<span class="etat-warn">${t('Link Down')}</span>`}</td></tr>`).join('')}</table></div>`;
};
PAGES['system-information/storage'] = async r => {
  const st = (await membres(`${SYS}/Storage`))[0];
  const d = await Promise.all(st.Drives.map(x => get(x['@odata.id'])));
  const c = st.StorageControllers[0];
  $('#page').innerHTML = `${onglets(T_SYS, r)}<h1>Storage</h1><div class="carte"><h2>${esc(c.Name)}</h2>${cv([['Status', sante(c.Status.Health)],
    ['Firmware Version', esc(c.FirmwareVersion)], ['Physical Drives', String(d.length)]])}</div>
  <div class="carte"><h2>Physical Drives</h2><table><tr><th>Location</th><th>Capacity</th><th>Media Type</th><th>Interface</th><th>Serial Number</th><th>Status</th></tr>
    ${d.map(x => `<tr><td>${esc(x.PhysicalLocation?.PartLocation?.ServiceLabel || x.Name)}</td><td>${octets(x.CapacityBytes)}</td><td>${esc(x.MediaType)}</td><td>${esc(x.Protocol)}</td><td class="mono">${esc(x.SerialNumber)}</td><td>${sante(x.Status.Health)}</td></tr>`).join('')}</table></div>`;
};

// ------------------------------------------------------------------ Firmware
PAGES['firmware'] = async () => {
  const c = await membres('/redfish/v1/UpdateService/FirmwareInventory');
  $('#page').innerHTML = `<h1>Installed Firmware</h1><div class="carte"><table><tr><th>Firmware Name</th><th>Firmware Version</th></tr>
    ${c.map(x => `<tr><td>${esc(x.Name)}</td><td>${esc(x.Version)}</td></tr>`).join('')}</table>
    <div class="message">Firmware updates are not simulated: the component versions are set in the kbmc appliance (BMC definition).</div></div>`;
};

// ------------------------------------------------------------------ Remote Console & Media
PAGES['remote-console'] = async r => {
  $('#page').innerHTML = `${onglets(T_RC, r)}<h1>Launch</h1><div class="carte"><h2>HTML5 Integrated Remote Console</h2>
    <p>${t('Opens the console of the linked VM ({0}) in a new window.', esc(I().vm))}</p>
    <div class="actions"><button id="b-c">Launch</button></div></div>`;
  $('#b-c').onclick = ouvrirConsole;
};
PAGES['remote-console/virtual-media'] = async r => {
  const [cd, usb, st] = await Promise.all([get(`${MGR}/VirtualMedia/2`), get(`${MGR}/VirtualMedia/1`), etatUi()]);
  const e = st.vmedia?.['1'] || {};
  const lib = { etat: 'Status', image: 'Image URL', connecte: 'Connected', libre: 'Not connected' };
  $('#page').innerHTML = `${onglets(T_RC, r)}<h1>Virtual Media</h1>
  <div class="carte"><h2>Connect CD/DVD-ROM</h2>${blocMedia(e, lib)}
    <label for="url">Scripted Media URL</label><input id="url" size="60" ${cd.Inserted ? 'disabled' : ''} title="http://server/path/image.iso">
    <label><input type="checkbox" id="bonr" class="mw0" ${cd.Oem?.Hpe?.BootOnNextServerReset ? 'checked' : ''}> Boot on Next Reset</label>
    <div class="actions"><button id="b-ins" ${cd.Inserted ? 'disabled' : ''}>Insert Media</button><button class="second" id="b-ej" ${cd.Inserted ? '' : 'disabled'}>Eject Media</button>
      <button class="second" id="b-bonr">Apply</button></div></div>
  <div class="carte"><h2>Connect Virtual Floppy/USB key</h2>${cv([['Status', esc(usb.Inserted ? t('Connected') : t('Not connected'))]])}
    <div class="message">The linked VM has no removable drive: only the CD/DVD-ROM device is connected to it.</div></div>`;
  $('#b-ins').onclick = async () => {
    const u = $('#url').value.trim();
    if (!u) return message(t('The media URL is required.'), 'erreur');
    await action(() => api('POST', `${MGR}/VirtualMedia/2/Actions/Oem/Hpe/HpeiLOVirtualMedia.InsertVirtualMedia`, { Image: u }), t('Media insertion started.'));
    if ($('#bonr').checked) await action(() => api('PATCH', `${MGR}/VirtualMedia/2`, { Oem: { Hpe: { BootOnNextServerReset: true } } }));
    suivre('virtual-media');
  };
  $('#b-ej').onclick = async () => { await action(() => api('POST', `${MGR}/VirtualMedia/2/Actions/Oem/Hpe/HpeiLOVirtualMedia.EjectVirtualMedia`, {}), t('Media ejected.')); rendre(); };
  $('#b-bonr').onclick = async () => { await action(() => api('PATCH', `${MGR}/VirtualMedia/2`, { Oem: { Hpe: { BootOnNextServerReset: $('#bonr').checked } } }), t('Settings applied.')); rendre(); };
  barres();
  if (['telechargement', 'depot', 'montage'].includes(e.etat)) suivre('virtual-media');
};

// ------------------------------------------------------------------ Power & Thermal
PAGES['power-thermal'] = async r => {
  const s = await get(SYS);
  $('#page').innerHTML = `${onglets(T_PWR, r)}<h1>Server Power</h1><div class="carte"><h2>Virtual Power Button</h2>
    ${cv([['System Power', alim(s.PowerState)], ['POST State', esc(s.Oem?.Hpe?.PostState || '')]])}
    <div class="actions">${BOUTON.map(([ty, n]) => `<button class="${ty === 'PushPowerButton' ? '' : 'second'}" data-btn="${ty}">${esc(n)}</button>`).join('')}</div></div>
  <div class="carte"><h2>System Power Restore Settings</h2>${cv([['Auto Power-On', esc(s.Oem?.Hpe?.PowerAutoOn || '')], ['Power-On Delay', esc(s.Oem?.Hpe?.PowerOnDelay || '')]])}</div>`;
  document.querySelectorAll('[data-btn]').forEach(b => b.onclick = async () => {
    if (b.dataset.btn !== 'PushPowerButton' && !confirm(`${b.textContent} ?`)) return;
    await action(() => envoyerBouton(b.dataset.btn), t('{0}: operation successful.', b.textContent));
    setTimeout(rendre, 1500); setTimeout(rendre, 6000);
  });
};
PAGES['power-thermal/meter'] = async r => {
  const p = (await get(`${CHS}/Power`)).PowerControl[0];
  $('#page').innerHTML = `${onglets(T_PWR, r)}<h1>Power Meter</h1><div class="carte">${cv([['Present Power Reading', `${p.PowerConsumedWatts} W`],
    ['Average Power Reading', `${p.PowerMetrics.AverageConsumedWatts} W`], ['Maximum Power', `${p.PowerMetrics.MaxConsumedWatts} W`],
    ['Minimum Power', `${p.PowerMetrics.MinConsumedWatts} W`], ['Power Capacity', `${p.PowerCapacityWatts} W`]])}</div>`;
};
PAGES['power-thermal/fans'] = async r => {
  const f = (await get(`${CHS}/Thermal`)).Fans;
  $('#page').innerHTML = `${onglets(T_PWR, r)}<h1>Fans</h1><div class="carte"><table><tr><th>Fan</th><th>Status</th><th>Speed</th></tr>
    ${f.map(x => `<tr><td>${esc(x.Name)}</td><td>${sante(x.Status.Health)}</td><td>${x.Reading} %</td></tr>`).join('')}</table></div>`;
};
PAGES['power-thermal/temperatures'] = async r => {
  const tp = (await get(`${CHS}/Thermal`)).Temperatures;
  $('#page').innerHTML = `${onglets(T_PWR, r)}<h1>Temperatures</h1><div class="carte"><table><tr><th>Sensor</th><th>Status</th><th>Reading</th><th>Thresholds</th></tr>
    ${tp.map(x => `<tr><td>${esc(x.Name)}</td><td>${sante(x.Status.Health)}</td><td>${x.ReadingCelsius} °C</td><td>${t('Caution: {0} °C; Critical: {1} °C', x.UpperThresholdCritical, x.UpperThresholdFatal)}</td></tr>`).join('')}</table></div>`;
};

// ------------------------------------------------------------------ iLO Dedicated Network Port
PAGES['network'] = async () => {
  const [n, p] = await Promise.all([get(`${MGR}/EthernetInterfaces/1`), get(`${MGR}/NetworkProtocol`)]);
  const ip = n.IPv4Addresses[0] || {};
  $('#page').innerHTML = `<h1>iLO Dedicated Network Port — Summary</h1><div class="grille">
    <div class="carte"><h2>Network Summary</h2>${cv([['iLO Hostname', esc(n.HostName)], ['MAC Address', mono(n.MACAddress)],
      ['IPv4 Address', esc(ip.Address)], ['Subnet Mask', esc(ip.SubnetMask)], ['Default Gateway', esc(ip.Gateway)],
      ['DHCPv4 Status', t('Disabled')], ['Link State', t('{0} Mb/s, full duplex', n.SpeedMbps)]])}
      <div class="message">The address of this simulated BMC is its dedicated IP, assigned in the kbmc appliance.</div></div>
    <div class="carte"><h2>Access Settings</h2>${cv([['Web Server (HTTPS)', `${p.HTTPS.ProtocolEnabled ? t('Enabled') : t('Disabled')} · ${p.HTTPS.Port}`],
      ['Secure Shell (SSH)', `${p.SSH.ProtocolEnabled ? t('Enabled') : t('Disabled')} · ${p.SSH.Port}`],
      ['IPMI/DCMI over LAN', `${p.IPMI.ProtocolEnabled ? t('Enabled') : t('Disabled')} · ${p.IPMI.Port}`],
      ['Remote Console', `${t('Enabled')} · ${p.KVMIP.Port}`], ['SNMP', t('Disabled')]])}</div></div>`;
};

// ------------------------------------------------------------------ Administration
const PRIV = [['LoginPriv', 'Login'], ['RemoteConsolePriv', 'Remote Console'], ['VirtualPowerAndResetPriv', 'Virtual Power and Reset'],
  ['VirtualMediaPriv', 'Virtual Media'], ['HostBIOSConfigPriv', 'Host BIOS'], ['iLOConfigPriv', 'Configure iLO Settings'],
  ['UserConfigPriv', 'Administer User Accounts']];
PAGES['administration'] = async r => {
  const c = await membres('/redfish/v1/AccountService/Accounts');
  $('#page').innerHTML = `${onglets(T_ADM, r)}<h1>User Management</h1><div class="carte"><h2>Local Users</h2>
    <div class="actions mb10"><button id="b-new">New</button></div>
    <table><tr><th>Login Name</th><th>User Name</th><th>Privileges</th><th></th></tr>
    ${c.map(x => `<tr><td>${esc(x.Oem?.Hpe?.LoginName || x.UserName)}</td><td>${esc(x.UserName)}</td><td>${esc(PRIV.filter(([k]) => x.Oem?.Hpe?.Privileges?.[k]).map(([, n]) => t(n)).join(', '))}</td>
      <td><button class="second" data-edit="${esc(x.Id)}">Edit</button></td></tr>`).join('')}</table></div>
  <dialog id="dlg"><form method="dialog"><h2 id="dlg-t"></h2>
    <label>Login Name</label><input id="un" maxlength="39">
    <label>Password</label><input id="pw" type="password" autocomplete="new-password">
    <label>Confirm Password</label><input id="pw2" type="password" autocomplete="new-password">
    <label>User Role</label><select id="ro"><option value="Administrator">Administrator</option><option value="Operator">Operator</option><option value="ReadOnly">Read Only</option></select>
    <div class="actions"><button value="ok">Add User</button><button class="second" value="annuler" formnovalidate>Cancel</button>
      <button class="danger" value="suppr" formnovalidate id="b-sup">Delete</button></div></form></dialog>`;
  const ouvrir = x => {
    $('#dlg-t').textContent = x ? t('Edit user {0}', x.UserName) : t('New user');
    $('#un').value = x ? x.UserName : ''; $('#pw').value = $('#pw2').value = '';
    $('#ro').value = x ? x.RoleId : 'ReadOnly';
    $('#b-sup').hidden = !x;
    const dlg = $('#dlg');
    dlg.onclose = async () => {
      if (dlg.returnValue === 'suppr') { if (confirm(t('Delete this user?'))) await action(() => api('DELETE', x['@odata.id']), t('User deleted.')); return rendre(); }
      if (dlg.returnValue !== 'ok') return;
      if ($('#pw').value !== $('#pw2').value) return message(t('Passwords do not match.'), 'erreur');
      const corps = { UserName: $('#un').value.trim(), RoleId: $('#ro').value };
      if ($('#pw').value) corps.Password = $('#pw').value;
      await action(() => x ? api('PATCH', x['@odata.id'], corps) : api('POST', '/redfish/v1/AccountService/Accounts', corps), t('User saved.'));
      rendre();
    };
    dlg.showModal();
  };
  $('#b-new').onclick = () => ouvrir(null);
  document.querySelectorAll('[data-edit]').forEach(b => b.onclick = () => ouvrir(c.find(y => y.Id === b.dataset.edit)));
};
const UNE_FOIS = [['None', 'No One-Time Boot'], ['Cd', 'CD/DVD Drive'], ['Usb', 'USB Storage Device'], ['Pxe', 'Network Device'],
  ['Hdd', 'Hard Drive'], ['BiosSetup', 'System Utilities'], ['Utilities', 'Intelligent Provisioning']];
PAGES['administration/boot-order'] = async r => {
  const s = await get(SYS);
  const b = s.Boot;
  const opt = await Promise.all((await get(`${SYS}/BootOptions`)).Members.map(x => get(x['@odata.id'])));
  const courant = b.BootSourceOverrideEnabled === 'Disabled' ? 'None' : b.BootSourceOverrideTarget;
  $('#page').innerHTML = `${onglets(T_ADM, r)}<h1>Boot Order</h1>
  <div class="carte"><h2>Server Boot Mode</h2>${cv([['The server is configured for', esc(b.BootSourceOverrideMode === 'UEFI' ? t('UEFI Mode') : t('Legacy BIOS Mode'))]])}</div>
  <div class="carte"><h2>UEFI Boot Order</h2><table>${opt.map((x, i) => `<tr><td>${i + 1}</td><td>${esc(x.DisplayName)}</td></tr>`).join('')}</table></div>
  <div class="carte"><h2>One-Time Boot Status</h2>${cv([['Current One-Time Boot Option', esc(t((UNE_FOIS.find(x => x[0] === courant) || ['', courant])[1]))]])}
    <label for="otb">Select One-Time Boot Option</label><select id="otb">${UNE_FOIS.map(([k, n]) => `<option value="${k}" ${k === courant ? 'selected' : ''}>${esc(n)}</option>`).join('')}</select>
    <div class="actions"><button id="b-otb">Apply</button></div></div>`;
  $('#b-otb').onclick = async () => {
    const v = $('#otb').value;
    await action(() => api('PATCH', SYS, { Boot: { BootSourceOverrideTarget: v, BootSourceOverrideEnabled: v === 'None' ? 'Disabled' : 'Once' } }), t('One-time boot option applied.'));
    rendre();
  };
};
PAGES['administration/licensing'] = async r => {
  const l = await get(`${MGR}/LicenseService/1`);
  $('#page').innerHTML = `${onglets(T_ADM, r)}<h1>Licensing</h1><div class="carte">${cv([['License', esc(l.License)], ['Status', esc(t('Valid'))],
    ['Activation Key', mono(l.LicenseKey)], ['License Type', esc(l.LicenseType)]])}
    <div class="message">The license level of a simulated BMC is chosen in the kbmc appliance; Virtual Media and the Remote Console require iLO Advanced.</div></div>`;
};

// ------------------------------------------------------------------ Security
PAGES['security'] = async () => {
  const c = await get('/kbmc/ui/api/certificat');
  $('#page').innerHTML = `<h1>SSL Certificate</h1><div class="carte"><h2>Certificate Information</h2>${cv([['Issued To', esc(c.sujet)],
    ['Issued By', esc(c.emetteur)], ['Valid From', date(c.debut)], ['Valid Until', date(c.fin)], ['Serial Number', mono(c.serie)],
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
  menus: MENUS, pages: PAGES, accueil: 'information', disposition: 'lateral',
  titre: i => i.solution, titreConnexion: i => `${i.solution} — ${i.modele}`, libelleSerie: 'Serial Number',
  libelleUtilisateur: 'Login Name', boutonConsole: 'HTML5 Console', boutonDeconnexion: 'Log Out',
});
