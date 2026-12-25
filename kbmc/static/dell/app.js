// kbmc — interface web d'une BMC simulée. Organisation des menus, parcours et noms de champs conformes à
// l'interface iDRAC 8 / 9 / 10 (documentation publique) ; code, textes d'aide et visuels propres à kbmc.
// Toutes les données viennent du service Redfish de la BMC (jeton de session X-Auth-Token).

import { t, charger, observer } from '/static/commun/i18n.js';
import { selecteurs, brancherSelecteurs, langue } from '/static/commun/prefs.js';

const SYS = '/redfish/v1/Systems/System.Embedded.1';
const MGR = '/redfish/v1/Managers/iDRAC.Embedded.1';
const CHS = '/redfish/v1/Chassis/System.Embedded.1';
const $ = (s, r = document) => r.querySelector(s);
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
let INFO = {};
let jeton = sessionStorage.getItem('kbmc-jeton');
let utilisateur = sessionStorage.getItem('kbmc-user') || '';
let minuterie = null;
// Variantes : iDRAC 8 (média virtuel sous Managers), iDRAC 9 (selon le firmware), iDRAC 10 (sous Systems).
const produit = () => (INFO.produit || '').replace('Dell ', '');
const mediaSysteme = () => INFO.variante?.media_systeme ?? (parseInt(INFO.firmware) >= 6);

class ErreurApi extends Error {
  constructor(statut, corps) {
    const ext = corps?.error?.['@Message.ExtendedInfo']?.[0];
    super(ext ? `${ext.MessageId.split('.').pop()} : ${ext.Message}` : `HTTP ${statut}`);
    this.statut = statut;
  }
}

async function api(methode, chemin, corps) {
  const h = { 'X-Auth-Token': jeton || '', 'X-Kbmc-Langue': langue() };
  if (corps !== undefined) h['Content-Type'] = 'application/json';
  const r = await fetch(chemin, { method: methode, headers: h, body: corps !== undefined ? JSON.stringify(corps) : undefined });
  if (r.status === 401 && chemin !== '/redfish/v1/SessionService/Sessions') { deconnexion(false); throw new ErreurApi(401, null); }
  const ct = r.headers.get('content-type') || '';
  const d = ct.includes('json') ? await r.json().catch(() => null) : null;
  if (!r.ok) throw new ErreurApi(r.status, d);
  return { donnees: d, entetes: r.headers, statut: r.status };
}
// Changement de page pendant un chargement : la page abandonnée ne doit plus écrire dans la nouvelle.
let generation = 0;
class Abandon extends Error {}
const get = async p => {
  const g = generation;
  const d = (await api('GET', p)).donnees;
  if (g !== generation) throw new Abandon();
  return d;
};

function message(txt, type = '') {
  const m = $('#messages');
  if (!m) return alert(txt);
  const d = document.createElement('div');
  d.className = 'message ' + type;
  d.textContent = txt;
  m.prepend(d);
  setTimeout(() => d.remove(), type === 'erreur' ? 15000 : 7000);
}
async function action(fn, ok) {
  try { const r = await fn(); if (ok) message(ok, 'ok'); return r; } catch (e) { if (e.statut !== 401) message(e.message, 'erreur'); }
}

// ------------------------------------------------------------------ connexion
async function connexion(ev) {
  ev.preventDefault();
  const u = $('#u').value.trim(), p = $('#p').value;
  try {
    const r = await api('POST', '/redfish/v1/SessionService/Sessions', { UserName: u, Password: p });
    jeton = r.entetes.get('X-Auth-Token');
    sessionStorage.setItem('kbmc-jeton', jeton);
    sessionStorage.setItem('kbmc-session', r.entetes.get('Location'));
    sessionStorage.setItem('kbmc-user', u);
    utilisateur = u;
    location.hash = '#/dashboard';
    rendre();
  } catch (e) {
    $('#erreur-connexion').textContent = e.statut === 401 ? t('Login failed: incorrect user name or password.') : e.message;
  }
}
async function deconnexion(appeler = true) {
  const s = sessionStorage.getItem('kbmc-session');
  if (appeler && s) { try { await api('DELETE', s); } catch (e) { /* session déjà close */ } }
  jeton = null;
  sessionStorage.clear();
  rendre();
}
function pageConnexion() {
  $('#app').innerHTML = `
  <div class="connexion"><div class="carte">
    <h1>${esc(produit())}</h1>
    <div class="sous-titre">${esc(INFO.nom || '')} · ${esc(INFO.modele || '')} · Service Tag ${esc(INFO.service_tag || '')}</div>
    <form id="f-connexion">
      <label for="u">Username</label><input id="u" autocomplete="username" required autofocus>
      <label for="p">Password</label><input id="p" type="password" autocomplete="current-password" required>
      <label for="dom">Domain</label><select id="dom"><option>This iDRAC</option></select>
      <div class="actions"><button type="submit">Log In</button></div>
      <div id="erreur-connexion" class="etat-ko mt10"></div>
    </form>
    <div class="actions">${selecteurs()}</div>
  </div></div>`;
  $('#f-connexion').addEventListener('submit', connexion);
  brancherSelecteurs(changementPrefs);
}

// ------------------------------------------------------------------ squelette
const MENUS = [
  ['dashboard', 'Dashboard'],
  ['system', 'System', [['system', 'Overview'], ['system/inventory', 'Inventory']]],
  ['storage', 'Storage', [['storage', 'Overview'], ['storage/disks', 'Physical Disks']]],
  ['configuration', 'Configuration', [['configuration/virtual-console', 'Virtual Console'],
    ['configuration/virtual-media', 'Virtual Media'], ['configuration/bios', 'BIOS Settings']]],
  ['maintenance', 'Maintenance', [['maintenance/lclog', 'Lifecycle Log'], ['maintenance/jobs', 'Job Queue'],
    ['maintenance/update', 'System Update'], ['maintenance/sel', 'System Event Log']]],
  ['idrac', 'iDRAC Settings', [['idrac', 'Overview'], ['idrac/connectivity', 'Connectivity'], ['idrac/services', 'Services'],
    ['idrac/users', 'Users'], ['idrac/licenses', 'Licenses'], ['idrac/certificate', 'SSL Certificate']]],
];
function squelette(route) {
  const racine = route.split('/')[0];
  const m = MENUS.find(x => x[0] === racine);
  $('#app').innerHTML = `
  <header class="entete">
    <div class="produit">${esc(produit())} <small>${esc(INFO.modele)} · ${esc(INFO.nom)}</small></div>
    <div class="droite"><span>${esc(INFO.licence)} · ${esc(utilisateur)}</span>
      ${selecteurs()}<button id="b-console" class="second">Launch Virtual Console</button><button id="b-deco">Log Out</button></div>
  </header>
  <nav class="menu">${MENUS.map(x => `<a href="#/${x[0]}" class="${x[0] === racine ? 'actif' : ''}">${x[1]}</a>`).join('')}</nav>
  ${m && m[2] ? `<div class="sous">${m[2].map(s => `<a href="#/${s[0]}" class="${s[0] === route || (route === racine && s[0] === m[2][0][0]) ? 'actif' : ''}">${s[1]}</a>`).join('')}</div>` : ''}
  <main><div id="messages"></div><div id="page"><p class="attente">Loading…</p></div></main>`;
  $('#b-deco').onclick = () => deconnexion(true);
  $('#b-console').onclick = ouvrirConsole;
  brancherSelecteurs(changementPrefs);
}
// Langue : rechargement (les textes déjà traduits dans la page ne sont pas retraduits) ; thème : CSS seulement.
function changementPrefs(type) { if (type === 'langue') location.reload(); }
function ouvrirConsole() {
  sessionStorage.setItem('kbmc-jeton', jeton);
  window.open('/static/console.html', 'kbmc-console-' + (INFO.nom || ''), 'width=1100,height=860');
}

// ------------------------------------------------------------------ outils d'affichage
const cv = lignes => `<table class="cv">${lignes.map(([k, v]) => `<tr><th>${esc(k)}</th><td>${v}</td></tr>`).join('')}</table>`;
const sante = h => h === 'OK' ? '<span class="etat-ok">Healthy</span>' : h === 'Warning' ? '<span class="etat-warn">Warning</span>' : `<span class="etat-ko">${esc(h || 'Unknown')}</span>`;
const alim = p => p === 'On' ? '<span class="pastille ok"></span>ON' : '<span class="pastille off"></span>OFF';
const octets = n => { const u = ['B', 'KB', 'MB', 'GB', 'TB']; let i = 0; n = Number(n); while (n >= 1024 && i < 4) { n /= 1024; i++; } return `${n.toFixed(n < 10 && i ? 2 : 0)} ${u[i]}`; };
const date = s => s ? esc(String(s).replace('T', ' ').slice(0, 19)) : '';

const ETAPES_MEDIA = { telechargement: 'downloading', depot: 'uploading to the datastore', montage: 'mounting', erreur: 'error' };
const POWER = [['On', 'Power On System'], ['ForceOff', 'Power Off System'], ['GracefulShutdown', 'Graceful Shutdown'],
  ['ForceRestart', 'Reset System (warm boot)'], ['PowerCycle', 'Power Cycle System (cold boot)']];
function menuAlimentation(id) {
  return `<div class="menu-deroulant" id="${id}"><button>Power Control ▾</button><div class="liste">
    ${POWER.map(([t, n]) => `<button data-reset="${t}">${n}</button>`).join('')}</div></div>`;
}
function brancherAlimentation(id, apres) {
  const m = $('#' + id);
  m.firstElementChild.onclick = () => m.classList.toggle('ouvert');
  m.querySelectorAll('[data-reset]').forEach(b => b.onclick = async () => {
    m.classList.remove('ouvert');
    const typ = b.dataset.reset;
    if (typ !== 'On' && !confirm(`${b.textContent} ?`)) return;
    await action(() => api('POST', `${SYS}/Actions/ComputerSystem.Reset`, { ResetType: typ }), t('{0}: operation successful.', b.textContent));
    setTimeout(apres, 1500);
  });
}

// ------------------------------------------------------------------ pages
const PAGES = {};

PAGES['dashboard'] = async () => {
  const [s, m, lc, lic] = await Promise.all([get(SYS), get(MGR), get(`${MGR}/LogServices/Lclog/Entries`),
    get('/redfish/v1/LicenseService/Licenses')]);
  const etat = await get('/kbmc/ui/api/etat').catch(e => { if (e instanceof Abandon) throw e; return { notes: [] }; });
  const ip = INFO.ip;
  $('#page').innerHTML = `
  <h1>Dashboard</h1>
  <div class="actions mb14">${menuAlimentation('alim')}
    <button class="second" id="b-ident">${s.LocationIndicatorActive ? 'Stop Identify' : 'Identify System'}</button>
    <button class="second" id="b-rafr">Refresh</button></div>
  <div class="grille">
    <div class="carte"><h2>System Health</h2>${cv([['Overall', sante(s.Status.HealthRollup)], ['Power State', alim(s.PowerState)],
      ['CPU', sante('OK')], ['Memory', sante('OK')], ['Storage', sante('OK')], ['Power Supplies', sante('OK')], ['Fans', sante('OK')]])}</div>
    <div class="carte"><h2>System Information</h2>${cv([['Power State', alim(s.PowerState)], ['Model', esc(s.Model)],
      ['Host Name', esc(s.HostName || '')], ['Operating System', ''], ['Service Tag', esc(s.SKU)],
      ['BIOS Version', esc(s.BiosVersion)], ['iDRAC Firmware Version', esc(m.FirmwareVersion)], ['IP Address(es)', esc(ip)],
 ['License', esc(INFO.licence)],
      ['Linked virtual machine (kbmc)', esc(INFO.vm)]])}</div>
    <div class="carte"><h2>Virtual Console</h2>
      <div class="apercu" id="apercu">${s.PowerState === 'On' ? '<span class="attente">Loading preview…</span>' : 'Server is powered off'}</div>
      <div class="actions"><button id="b-console2">Launch Virtual Console</button><button class="second" id="b-apercu">Refresh Preview</button></div></div>
    <div class="carte"><h2>Recent Logs</h2><table><tr><th>Severity</th><th>Date and Time</th><th>Description</th></tr>
      ${(lc.Members || []).slice(0, 8).map(e => `<tr><td>${e.Severity === 'OK' ? '<span class="etat-ok">●</span>' : '<span class="etat-warn">●</span>'}</td><td>${date(e.Created)}</td><td data-brut>${esc(e.Message)}</td></tr>`).join('')}</table>
      <div class="actions"><a href="#/maintenance/lclog">View all</a></div></div>
    <div class="carte"><h2>Notes</h2><table>${(etat.notes || []).slice().reverse().map(n => `<tr><td>${date(new Date(n.ts * 1000).toISOString())}</td><td>${esc(n.user)}</td><td>${esc(n.texte)}</td></tr>`).join('') || '<tr><td class="attente">No notes</td></tr>'}</table>
      <div class="ligne-champs"><div><label for="note">Add Note</label><input id="note" maxlength="255"></div><button id="b-note">Save</button></div></div>
  </div>`;
  brancherAlimentation('alim', () => rendre());
  $('#b-console2').onclick = ouvrirConsole;
  $('#b-rafr').onclick = () => rendre();
  $('#b-ident').onclick = () => action(() => api('PATCH', SYS, { LocationIndicatorActive: !s.LocationIndicatorActive })).then(() => rendre());
  $('#b-note').onclick = () => action(() => api('POST', '/kbmc/ui/api/notes', { texte: $('#note').value })).then(() => rendre());
  const apercu = async () => {
    if (s.PowerState !== 'On') return;
    const r = await fetch('/kbmc/ui/api/capture', { headers: { 'X-Auth-Token': jeton } });
    if (r.ok) { const u = URL.createObjectURL(await r.blob()); $('#apercu').innerHTML = `<img alt="Virtual console preview" src="${u}">`; }
    else $('#apercu').textContent = 'Preview unavailable';
  };
  $('#b-apercu').onclick = apercu;
  apercu();
};

PAGES['system'] = async () => {
  const [s, c] = await Promise.all([get(SYS), get(CHS)]);
  const [cpus, mem, nics] = await Promise.all([get(`${SYS}/Processors`), get(`${SYS}/Memory`), get(`${SYS}/EthernetInterfaces`)]);
  const cpu = await Promise.all(cpus.Members.map(x => get(x['@odata.id'])));
  const dimm = await Promise.all(mem.Members.map(x => get(x['@odata.id'])));
  const nic = await Promise.all(nics.Members.map(x => get(x['@odata.id'])));
  $('#page').innerHTML = `<h1>System</h1>
  <div class="grille">
    <div class="carte"><h2>System Details</h2>${cv([['Model', esc(s.Model)], ['Service Tag', esc(s.SKU)], ['Asset Tag', esc(s.AssetTag)],
      ['BIOS Version', esc(s.BiosVersion)], ['System UUID', `<span class="mono">${esc(s.UUID)}</span>`], ['Power State', alim(s.PowerState)],
      ['Chassis Type', esc(c.ChassisType)], ['Boot Mode', esc(s.Boot.BootSourceOverrideMode)]])}</div>
    <div class="carte"><h2>CPU</h2><table><tr><th>Socket</th><th>Model</th><th>Cores</th><th>Speed</th><th>Status</th></tr>
      ${cpu.map(x => `<tr><td>${esc(x.Socket)}</td><td>${esc(x.Model)}</td><td>${x.TotalCores}</td><td>${x.OperatingSpeedMHz} MHz</td><td>${sante(x.Status.Health)}</td></tr>`).join('')}</table></div>
    <div class="carte"><h2>Memory</h2><p>${t('Total: {0} GB', s.MemorySummary.TotalSystemMemoryGiB)}</p><table><tr><th>Slot</th><th>Size</th><th>Type</th><th>Speed</th><th>Status</th></tr>
      ${dimm.map(x => `<tr><td>${esc(x.DeviceLocator)}</td><td>${Math.round(x.CapacityMiB / 1024)} GB</td><td>${esc(x.MemoryDeviceType)}</td><td>${x.OperatingSpeedMhz} MT/s</td><td>${sante(x.Status.Health)}</td></tr>`).join('')}</table></div>
    <div class="carte"><h2>Network Devices</h2><table><tr><th>Port</th><th>MAC Address</th><th>Link</th></tr>
      ${nic.map(x => `<tr><td>${esc(x.Id)}</td><td class="mono">${esc(x.MACAddress)}</td><td>${x.LinkStatus === 'LinkUp' ? '<span class="etat-ok">Up</span>' : '<span class="etat-warn">Down</span>'}</td></tr>`).join('')}</table></div>
  </div>`;
};

PAGES['system/inventory'] = async () => {
  const fw = await get('/redfish/v1/UpdateService/FirmwareInventory');
  const comp = await Promise.all(fw.Members.map(x => get(x['@odata.id'])));
  const s = await get(SYS);
  $('#page').innerHTML = `<h1>Inventory</h1>
  <div class="carte"><h2>Firmware Inventory</h2><table><tr><th>Component</th><th>Version</th><th>Status</th></tr>
    ${comp.map(x => `<tr><td>${esc(x.Name)}</td><td>${esc(x.Version)}</td><td>${sante(x.Status.Health)}</td></tr>`).join('')}</table></div>
  <div class="carte"><h2>Hardware Inventory</h2>${cv([['System', esc(s.Model)], ['Processors', `${s.ProcessorSummary.Count} × ${esc(s.ProcessorSummary.Model)}`],
    ['Memory', `${s.MemorySummary.TotalSystemMemoryGiB} GB`], ['Service Tag', esc(s.SKU)]])}</div>`;
};

PAGES['storage'] = async () => {
  const st = await get(`${SYS}/Storage/RAID.Integrated.1-1`);
  const c = st.StorageControllers[0];
  $('#page').innerHTML = `<h1>Storage</h1><div class="grille">
    <div class="carte"><h2>Controllers</h2>${cv([['Name', esc(c.Name)], ['Firmware Version', esc(c.FirmwareVersion)], ['Status', sante(c.Status.Health)],
      ['Cache Memory Size', `${c.CacheSummary.TotalCacheSizeMiB} MB`], ['Physical Disks', String(st['Drives@odata.count'])], ['Virtual Disks', '0']])}</div></div>`;
};

PAGES['storage/disks'] = async () => {
  const st = await get(`${SYS}/Storage/RAID.Integrated.1-1`);
  const d = await Promise.all(st.Drives.map(x => get(x['@odata.id'])));
  $('#page').innerHTML = `<h1>Physical Disks</h1><div class="carte"><table>
    <tr><th>Name</th><th>State</th><th>Capacity</th><th>Media Type</th><th>Bus Protocol</th><th>Serial Number</th><th>Status</th></tr>
    ${d.map(x => `<tr><td>${esc(x.Name)}</td><td>Ready</td><td>${octets(x.CapacityBytes)}</td><td>${esc(x.MediaType)}</td><td>${esc(x.Protocol)}</td><td class="mono">${esc(x.SerialNumber)}</td><td>${sante(x.Status.Health)}</td></tr>`).join('')}</table></div>`;
};

PAGES['configuration'] = () => PAGES['configuration/virtual-console']();
PAGES['configuration/virtual-console'] = async () => {
  const a = (await get(`${MGR}/Attributes`)).Attributes;
  $('#page').innerHTML = `<h1>Virtual Console</h1><div class="carte">${cv([['Enabled', esc(a['VirtualConsole.1.Enable'])],
    ['Plug-in Type', esc(a['VirtualConsole.1.PluginType'])], ['Max Sessions', esc(a['VirtualConsole.1.MaxSessions'])],
    ['Video Encryption', 'Enabled'], ['Local Server Video', 'Enabled']])}
    <div class="actions"><button id="b-c">Launch Virtual Console</button></div></div>`;
  $('#b-c').onclick = ouvrirConsole;
};

PAGES['configuration/virtual-media'] = async () => {
  const a = (await get(`${MGR}/Attributes`)).Attributes;
  const coll = mediaSysteme() ? `${SYS}/VirtualMedia` : `${MGR}/VirtualMedia`;
  const vm = await Promise.all((await get(coll)).Members.map(x => get(x['@odata.id'])));
  const etat = await get('/kbmc/ui/api/etat').catch(e => { if (e instanceof Abandon) throw e; return { vmedia: {} }; });
  const bloc = (v, i) => {
    const e = etat.vmedia?.[String(i + 1)] || {};
    const prog = e.progression && e.progression.total ? Math.round(100 * e.progression.lu / e.progression.total) : null;
    return `<div class="carte"><h2>${t('Remote File Share {0} — {1}', i + 1, esc(t(v.Name)))}</h2>
    ${cv([['Status', v.Inserted ? (e.etat === 'connecte' ? '<span class="etat-ok">Connected</span>' : `<span class="etat-warn">${t('Connecting ({0})', esc(t(ETAPES_MEDIA[e.etat] || e.etat || '')))}</span>`) : 'Not connected'],
      ['Image File Path', esc(v.Image || '')], ['Protocol', esc(v.TransferProtocolType || '')]])}
    ${prog !== null && e.etat !== 'connecte' ? `<div class="barre-prog"><div data-prog="${prog}"></div></div>` : ''}
    ${e.erreur ? `<div class="message erreur" data-brut>${esc(e.erreur)}</div>` : ''}
    <div class="ligne-champs">
      <div><label>Image File Path</label><input id="img${i}" title="http://server/path/image.iso · nfs-server:/path/image.iso · //cifs-server/share/image.iso" size="48" ${v.Inserted ? 'disabled' : ''}></div>
      <div><label>Domain Name</label><input id="dom${i}" ${v.Inserted ? 'disabled' : ''}></div>
      <div><label>User Name</label><input id="usr${i}" ${v.Inserted ? 'disabled' : ''}></div>
      <div><label>Password</label><input id="pwd${i}" type="password" ${v.Inserted ? 'disabled' : ''}></div>
    </div>
    <div class="actions"><button data-cx="${i}" ${v.Inserted ? 'disabled' : ''}>Connect</button><button class="second" data-dx="${i}" ${v.Inserted ? '' : 'disabled'}>Disconnect</button></div></div>`;
  };
  $('#page').innerHTML = `<h1>Virtual Media</h1>
  <div class="carte"><h2>Attached Media</h2>${cv([['Attach Mode', esc(a['VirtualMedia.1.Attached'])], ['Boot Once', esc(a['VirtualMedia.1.BootOnce'] || 'Disabled')],
    ['Floppy Emulation', 'Disabled']])}
    <div class="actions"><a href="#/configuration/bios">Next boot device: BIOS Settings › Boot Settings, or Virtual Console › Boot</a></div></div>
  ${vm.map(bloc).join('')}`;
  document.querySelectorAll('[data-prog]').forEach(e => { e.style.width = `${e.dataset.prog}%`; });   // CSP : pas d'attribut style
  vm.forEach((v, i) => {
    const b = $(`[data-cx="${i}"]`), d = $(`[data-dx="${i}"]`);
    b.onclick = async () => {
      const img = $(`#img${i}`).value.trim();
      if (!img) return message(t('Image File Path is required.'), 'erreur');
      const dom = $(`#dom${i}`).value.trim(), u = $(`#usr${i}`).value.trim();
      await action(() => api('POST', `${v['@odata.id']}/Actions/VirtualMedia.InsertMedia`,
        { Image: img, UserName: dom ? `${dom}\\${u}` : u || undefined, Password: $(`#pwd${i}`).value || undefined, Inserted: true, WriteProtected: true }),
        t('Remote File Share connection started.'));
      suivre();
    };
    d.onclick = async () => { await action(() => api('POST', `${v['@odata.id']}/Actions/VirtualMedia.EjectMedia`, {}), t('Disconnected.')); rendre(); };
  });
  const suivre = () => { clearTimeout(minuterie); minuterie = setTimeout(() => { if (location.hash.endsWith('virtual-media')) rendre(); }, 2000); };
  if (Object.values(etat.vmedia || {}).some(e => ['telechargement', 'depot', 'montage'].includes(e.etat))) suivre();
};

PAGES['configuration/bios'] = async () => {
  const [b, att, reg, s] = await Promise.all([get(`${SYS}/Bios`), get(`${SYS}/Bios/Settings`), get('/redfish/v1/Registries/BiosAttributeRegistry'), get(SYS)]);
  const groupes = {};
  reg.RegistryEntries.Attributes.forEach(r => (groupes[r.MenuPath.slice(2)] ||= []).push(r));
  const noms = { SysInformation: 'System Information', BiosBootSettings: 'Boot Settings', ProcSettings: 'Processor Settings',
    MemSettings: 'Memory Settings', SysSecurity: 'System Security', SysProfileSettings: 'System Profile Settings' };
  const attente = att.Attributes || {};
  const champ = r => {
    const v = attente[r.AttributeName] ?? b.Attributes[r.AttributeName];
    if (r.ReadOnly || !r.Value) return `<td>${esc(b.Attributes[r.AttributeName])}</td>`;
    return `<td><select data-attr="${esc(r.AttributeName)}">${r.Value.map(x => `<option value="${esc(x.ValueName)}" ${x.ValueName === v ? 'selected' : ''}>${esc(x.ValueName)}</option>`).join('')}</select>
      ${r.AttributeName in attente ? `<span class="etat-warn"> ${t('pending (current: {0})', esc(b.Attributes[r.AttributeName]))}</span>` : ''}</td>`;
  };
  const boot = s.Boot;
  $('#page').innerHTML = `<h1>BIOS Settings</h1>
  <div class="carte"><h2>One-Time Boot</h2>${cv([['Next boot device', `<select id="obd">${[['None', 'Normal Boot'], ['Cd', 'Virtual CD/DVD/ISO'], ['Pxe', 'PXE'], ['Hdd', 'Hard Disk'], ['BiosSetup', 'BIOS Setup']].map(([k, n]) => `<option value="${k}" ${boot.BootSourceOverrideTarget === k ? 'selected' : ''}>${n}</option>`).join('')}</select>`],
    ['Boot Once', `<select id="obo"><option value="Once" ${boot.BootSourceOverrideEnabled !== 'Continuous' ? 'selected' : ''}>Enabled</option><option value="Continuous" ${boot.BootSourceOverrideEnabled === 'Continuous' ? 'selected' : ''}>Disabled (persistent)</option></select>`],
    ['Current state', `${esc(boot.BootSourceOverrideTarget)} / ${esc(boot.BootSourceOverrideEnabled)}`]])}
    <div class="actions"><button id="b-obd">Apply</button></div></div>
  ${Object.entries(groupes).map(([g, l]) => `<div class="carte"><h2>${esc(noms[g] || g)}</h2><table class="cv">
    ${l.map(r => `<tr><th>${esc(r.DisplayName)}</th>${champ(r)}</tr>`).join('')}</table></div>`).join('')}
  <div class="carte"><div class="actions">
    <button id="b-apply">Apply</button><button class="second" id="b-reboot" ${Object.keys(attente).length ? '' : 'disabled'}>Apply And Reboot</button>
    <button class="second" id="b-next" ${Object.keys(attente).length ? '' : 'disabled'}>At Next Reboot</button>
    <button class="second" id="b-discard" ${Object.keys(attente).length ? '' : 'disabled'}>Discard All Pending</button></div></div>`;
  $('#b-obd').onclick = async () => {
    await action(() => api('PATCH', SYS, { Boot: { BootSourceOverrideTarget: $('#obd').value, BootSourceOverrideEnabled: $('#obd').value === 'None' ? 'Disabled' : $('#obo').value } }), t('Boot settings applied.'));
    rendre();
  };
  $('#b-apply').onclick = async () => {
    const ch = {};
    document.querySelectorAll('[data-attr]').forEach(e => { const k = e.dataset.attr; const cur = attente[k] ?? b.Attributes[k]; if (e.value !== cur) ch[k] = e.value; });
    if (!Object.keys(ch).length) return message(t('No changes.'));
    await action(() => api('PATCH', `${SYS}/Bios/Settings`, { Attributes: ch }), t('Pending values saved. Create a job (Apply And Reboot / At Next Reboot) to commit them.'));
    rendre();
  };
  const job = async redemarrer => {
    await action(async () => {
      await api('POST', `${MGR}/Jobs`, { TargetSettingsURI: `${SYS}/Bios/Settings` });
      if (redemarrer) await api('POST', `${SYS}/Actions/ComputerSystem.Reset`, { ResetType: s.PowerState === 'On' ? 'ForceRestart' : 'On' });
    }, redemarrer ? t('Job created; the server is rebooting to apply the BIOS settings.') : t('Job scheduled for the next reboot.'));
    rendre();
  };
  $('#b-reboot').onclick = () => job(true);
  $('#b-next').onclick = () => job(false);
  $('#b-discard').onclick = async () => { await action(() => api('POST', '/redfish/v1/Dell/Managers/iDRAC.Embedded.1/DellJobService/Actions/DellJobService.DeleteJobQueue', { JobID: 'JID_CLEARALL' }), t('Pending values discarded.')); rendre(); };
};

const journal = (titre, chemin, effacer) => async () => {
  const e = await get(chemin);
  $('#page').innerHTML = `<h1>${titre}</h1><div class="carte">
    ${effacer ? '<div class="actions mb10"><button class="second" id="b-clr">Clear Log</button></div>' : ''}
    <table><tr><th>Severity</th><th>Date and Time</th><th>Message ID</th><th>Description</th></tr>
    ${(e.Members || []).map(x => `<tr><td>${x.Severity === 'OK' ? '<span class="etat-ok">Informational</span>' : `<span class="etat-warn">${esc(x.Severity)}</span>`}</td><td>${date(x.Created)}</td><td class="mono">${esc(String(x.MessageId).split('.').pop())}</td><td data-brut>${esc(x.Message)}</td></tr>`).join('') || '<tr><td colspan="4" class="attente">No entries</td></tr>'}</table></div>`;
  if (effacer) $('#b-clr').onclick = async () => { if (confirm(t('Clear the System Event Log?'))) { await action(() => api('POST', `${SYS}/LogServices/Sel/Actions/LogService.ClearLog`, {}), t('Log cleared.')); rendre(); } };
};
PAGES['maintenance'] = journal('Lifecycle Log', `${MGR}/LogServices/Lclog/Entries`);
PAGES['maintenance/lclog'] = PAGES['maintenance'];
PAGES['maintenance/sel'] = journal('System Event Log', `${MGR}/LogServices/Sel/Entries`, true);

PAGES['maintenance/jobs'] = async () => {
  const l = await get(`${MGR}/Jobs`);
  const jobs = await Promise.all(l.Members.map(x => get(x['@odata.id'])));
  $('#page').innerHTML = `<h1>Job Queue</h1><div class="carte"><table>
    <tr><th></th><th>ID</th><th>Job</th><th>Status</th><th>Start Time</th><th>Expiration Time</th><th>Message</th><th>% Complete</th></tr>
    ${jobs.map(j => `<tr><td><input type="checkbox" data-jid="${esc(j.Id)}" class="mw0"></td><td class="mono">${esc(j.Id)}</td><td>${esc(j.Name)}</td><td>${esc(j.JobState)}</td><td>${esc(j.StartTime)}</td><td>${esc(j.EndTime)}</td><td data-brut>${esc(j.Message)}</td><td>${j.PercentComplete}</td></tr>`).join('') || '<tr><td colspan="8" class="attente">No jobs</td></tr>'}</table>
    <div class="actions"><button class="second" id="b-del">Delete</button><button class="second" id="b-all">Delete All</button></div></div>`;
  $('#b-del').onclick = async () => {
    for (const c of document.querySelectorAll('[data-jid]:checked')) await action(() => api('DELETE', `${MGR}/Jobs/${c.dataset.jid}`));
    rendre();
  };
  $('#b-all').onclick = async () => { await action(() => api('POST', '/redfish/v1/Dell/Managers/iDRAC.Embedded.1/DellJobService/Actions/DellJobService.DeleteJobQueue', { JobID: 'JID_CLEARALL' }), t('Job queue cleared.')); rendre(); };
};

PAGES['maintenance/update'] = async () => {
  const fw = await get('/redfish/v1/UpdateService/FirmwareInventory');
  const comp = await Promise.all(fw.Members.map(x => get(x['@odata.id'])));
  $('#page').innerHTML = `<h1>System Update</h1><div class="carte"><h2>Firmware</h2><table><tr><th>Component</th><th>Current Version</th></tr>
    ${comp.map(x => `<tr><td>${esc(x.Name)}</td><td>${esc(x.Version)}</td></tr>`).join('')}</table>
    <div class="message">Firmware updates are not simulated: the component versions are set in the kbmc appliance (BMC definition).</div></div>`;
};

PAGES['idrac'] = async () => {
  const [m, a] = await Promise.all([get(MGR), get(`${MGR}/Attributes`)]);
  const at = a.Attributes;
  $('#page').innerHTML = `<h1>iDRAC Settings</h1><div class="grille"><div class="carte"><h2>iDRAC Details</h2>${cv([
    ['Firmware Version', esc(m.FirmwareVersion)], ['Model', esc(m.Model)], ['DNS iDRAC Name', esc(at['NIC.1.DNSRacName'])],
    ['IPv4 Address', esc(at['IPv4.1.Address'])], ['MAC Address', `<span class="mono">${esc(at['NIC.1.MACAddress'])}</span>`],
    ['Date and Time', date(m.DateTime)], ['Simulated by', t('kbmc {0} — linked VM {1}', esc(INFO.kbmc), esc(INFO.vm))]])}</div></div>`;
};

PAGES['idrac/connectivity'] = async () => {
  const n = await get(`${MGR}/EthernetInterfaces/NIC.1`);
  const ip = n.IPv4Addresses[0] || {};
  $('#page').innerHTML = `<h1>Connectivity</h1><div class="grille">
    <div class="carte"><h2>Network Settings</h2>${cv([['Enable NIC', 'Enabled'], ['NIC Selection', 'Dedicated'], ['MAC Address', `<span class="mono">${esc(n.MACAddress)}</span>`],
      ['Auto Negotiation', 'On'], ['Network Speed', `${n.SpeedMbps} Mb/s`]])}</div>
    <div class="carte"><h2>IPv4 Settings</h2>${cv([['Enabled', 'Enabled'], ['Enable DHCP', 'Disabled'], ['Static IP Address', esc(ip.Address)],
      ['Static Gateway', esc(ip.Gateway)], ['Static Subnet Mask', esc(ip.SubnetMask)], ['DNS iDRAC Name', esc(n.HostName)]])}
      <div class="message">The address of this simulated BMC is its dedicated IP, assigned in the kbmc appliance.</div></div></div>`;
};

PAGES['idrac/services'] = async () => {
  const p = await get(`${MGR}/NetworkProtocol`);
  const ligne = (n, o) => [n, `${o.ProtocolEnabled ? '<span class="etat-ok">Enabled</span>' : '<span>Disabled</span>'} · port ${o.Port}`];
  $('#page').innerHTML = `<h1>Services</h1><div class="carte">${cv([ligne('Web Server (HTTPS)', p.HTTPS), ligne('SSH', p.SSH),
    ligne('IPMI over LAN', p.IPMI), ligne('Virtual Console', p.KVMIP), ligne('Telnet', p.Telnet), ligne('SNMP Agent', p.SNMP)])}
    <div class="message">Services are enabled or disabled in the kbmc appliance (BMC definition, services section).</div></div>`;
};

PAGES['idrac/users'] = async () => {
  const l = await get('/redfish/v1/AccountService/Accounts');
  const c = await Promise.all(l.Members.map(x => get(x['@odata.id'])));
  $('#page').innerHTML = `<h1>Users</h1><div class="carte"><h2>Local Users</h2><table>
    <tr><th>ID</th><th>Username</th><th>Role</th><th>Enabled</th><th></th></tr>
    ${c.filter(x => x.Id !== '1').map(x => `<tr><td>${x.Id}</td><td>${esc(x.UserName)}</td><td>${x.UserName ? esc(x.RoleId) : ''}</td><td>${x.UserName ? (x.Enabled ? 'Yes' : 'No') : ''}</td><td><button class="second" data-edit="${x.Id}">Edit</button></td></tr>`).join('')}</table></div>
  <dialog id="dlg"><form method="dialog" id="f-user"><h2 id="dlg-t"></h2>
    <label>User Name</label><input id="un" maxlength="16">
    <label>Password</label><input id="pw" type="password" maxlength="20" autocomplete="new-password">
    <label>Confirm Password</label><input id="pw2" type="password" maxlength="20" autocomplete="new-password">
    <label>User Role</label><select id="ro"><option value="Administrator">Administrator</option><option value="Operator">Operator</option><option value="ReadOnly">Read Only</option><option value="None">None</option></select>
    <label>Login</label><select id="en"><option value="1">Enabled</option><option value="0">Disabled</option></select>
    <div class="actions"><button value="ok">Save</button><button class="second" value="annuler" formnovalidate>Cancel</button>
      <button class="danger" value="suppr" formnovalidate>Delete user</button></div></form></dialog>`;
  document.querySelectorAll('[data-edit]').forEach(b => b.onclick = () => {
    const x = c.find(y => y.Id === b.dataset.edit);
    $('#dlg-t').textContent = t('User {0}', x.Id);
    $('#un').value = x.UserName; $('#pw').value = $('#pw2').value = '';
    $('#ro').value = x.UserName ? x.RoleId : 'ReadOnly'; $('#en').value = x.Enabled || !x.UserName ? '1' : '0';
    const dlg = $('#dlg');
    dlg.onclose = async () => {
      if (dlg.returnValue === 'suppr') { if (confirm(t('Delete this user?'))) await action(() => api('PATCH', x['@odata.id'], { UserName: '' }), t('User deleted.')); return rendre(); }
      if (dlg.returnValue !== 'ok') return;
      if ($('#pw').value !== $('#pw2').value) return message(t('Passwords do not match.'), 'erreur');
      const corps = { UserName: $('#un').value.trim(), RoleId: $('#ro').value, Enabled: $('#en').value === '1' };
      if ($('#pw').value) corps.Password = $('#pw').value;
      await action(() => api('PATCH', x['@odata.id'], corps), t('User saved.'));
      rendre();
    };
    dlg.showModal();
  });
};

PAGES['idrac/licenses'] = async () => {
  const l = await get('/redfish/v1/LicenseService/Licenses');
  const lic = await Promise.all(l.Members.map(x => get(x['@odata.id'])));
  $('#page').innerHTML = `<h1>Licenses</h1><div class="carte"><table><tr><th>Status</th><th>Description</th><th>Entitlement ID</th><th>Type</th></tr>
    ${lic.map(x => `<tr><td>${sante(x.Status.Health)}</td><td>${esc(x.Description)}</td><td class="mono">${esc(x.EntitlementId)}</td><td>${esc(x.LicenseType)}</td></tr>`).join('') || `<tr><td colspan="4">${esc(t('{0} — no license installed', INFO.licence))}</td></tr>`}</table>
    <div class="message">The license level of a simulated BMC is chosen in the kbmc appliance; Virtual Media and the Virtual Console require Enterprise or Datacenter.</div></div>`;
};

PAGES['idrac/certificate'] = async () => {
  const c = await get('/kbmc/ui/api/certificat');
  $('#page').innerHTML = `<h1>SSL Certificate</h1><div class="carte">${cv([['Mode', c.mode === 'imported' ? 'Custom (uploaded)' : 'Self-signed'],
    ['Subject', esc(c.sujet)], ['Issuer', esc(c.emetteur)], ['Valid From', date(c.debut)], ['Valid To', date(c.fin)],
    ['Serial Number', `<span class="mono">${esc(c.serie)}</span>`], ['SHA-256 Fingerprint', `<span class="mono">${esc(c.empreinte_sha256)}</span>`]])}
    <div class="actions"><button class="second" id="b-regen">Generate New Self-Signed Certificate</button></div>
    <h2 class="mt20">Upload Server Certificate</h2>
    <label>Certificate (PEM)</label><textarea id="crt" rows="6" cols="70"></textarea>
    <label>Private Key (PEM)</label><textarea id="key" rows="6" cols="70"></textarea>
    <div class="actions"><button id="b-up">Upload</button></div>
    <div class="message">A new certificate is used by the web server of this BMC within a few seconds; reload the page afterwards.</div></div>`;
  $('#b-regen').onclick = async () => { await action(() => api('POST', '/kbmc/ui/api/certificat', { action: 'regenerer' }), t('New certificate generated.')); };
  $('#b-up').onclick = async () => { await action(() => api('POST', '/kbmc/ui/api/certificat', { action: 'importer', certificat: $('#crt').value, cle: $('#key').value }), t('Certificate uploaded.')); };
};

// ------------------------------------------------------------------ routeur
async function rendre() {
  clearTimeout(minuterie);
  generation++;
  if (!jeton) return pageConnexion();
  const route = (location.hash.replace(/^#\//, '') || 'dashboard').replace(/\/$/, '');
  const f = PAGES[route] || PAGES['dashboard'];
  squelette(PAGES[route] ? route : 'dashboard');
  try { await f(); } catch (e) { if (!(e instanceof Abandon) && e.statut !== 401) $('#page').innerHTML = `<div class="message erreur">${esc(e.message)}</div>`; }
}

async function demarrer() {
  await charger();
  observer();
  INFO = await (await fetch('/kbmc/ui/info')).json();
  document.title = t('{0} — {1} (kbmc)', INFO.nom, INFO.solution);
  $('#lien-apropos').href = INFO.admin || '#';
  $('#bandeau-vm').textContent = t('VM: {0}', INFO.vm);
  window.addEventListener('hashchange', rendre);
  document.addEventListener('click', e => { if (!e.target.closest('.menu-deroulant')) document.querySelectorAll('.menu-deroulant.ouvert').forEach(m => m.classList.remove('ouvert')); });
  rendre();
}
demarrer();
