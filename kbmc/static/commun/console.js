// Console virtuelle : client RFB (noVNC, MPL-2.0) relié par la BMC simulée à la console de la VM (WebMKS de
// l'hyperviseur). Menus organisés comme ceux de la console de la famille simulée (Dell, HPE, Lenovo) ; les gestes
// passent par les points d'accès /kbmc/ui/api de la BMC (alimentation, démarrage unique, média virtuel).
import RFB from '/static/novnc/core/rfb.js';
import KeyTable from '/static/novnc/core/input/keysym.js';
import { t, charger, observer } from '/static/commun/i18n.js';
import { langue } from '/static/commun/prefs.js';

const $ = s => document.querySelector(s);
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const jeton = sessionStorage.getItem('kbmc-jeton');
let rfb = null;

function etat(x, type = '') { const e = $('#etat'); e.textContent = x; e.className = 'etat ' + type; }
async function api(m, p, c) {
  const r = await fetch(p, { method: m, headers: { 'X-Auth-Token': jeton, 'Content-Type': 'application/json', 'X-Kbmc-Langue': langue() }, body: c ? JSON.stringify(c) : undefined });
  const d = (r.headers.get('content-type') || '').includes('json') ? await r.json().catch(() => null) : null;
  if (!r.ok) throw new Error(d?.error?.['@Message.ExtendedInfo']?.[0]?.Message || d?.erreur || `HTTP ${r.status}`);
  return d;
}

// Menus par famille : [libellé, [[type, valeur, libellé], …]] ; types : reset, boot, macro, map, url, eject, ou bouton.
const POUVOIR = {
  dell: ['Power', [['reset', 'On', 'Power On System'], ['reset', 'ForceOff', 'Power Off System'],
    ['reset', 'GracefulShutdown', 'Graceful Shutdown'], ['reset', 'ForceRestart', 'Reset System (warm boot)'],
    ['reset', 'PowerCycle', 'Power Cycle System (cold boot)']]],
  hpe: ['Power Switch', [['reset', 'PushPowerButton', 'Momentary Press'], ['reset', 'ForceOff', 'Press and Hold'],
    ['reset', 'ForceRestart', 'Reset'], ['reset', 'PowerCycle', 'Cold Boot']]],
  lenovo: ['Power', [['reset', 'On', 'Power On Server'], ['reset', 'GracefulShutdown', 'Power Off Server Normally'],
    ['reset', 'ForceOff', 'Power Off Server Immediately'], ['reset', 'GracefulRestart', 'Restart Server Normally'],
    ['reset', 'ForceRestart', 'Restart Server Immediately'], ['boot', 'BiosSetup', 'Boot Server to System Setup']]],
};
const DEMARRAGE = {
  dell: ['Boot', [['boot', 'BiosSetup', 'BIOS Setup'], ['boot', 'Cd', 'Virtual CD/DVD/ISO'], ['boot', 'Pxe', 'PXE'],
    ['boot', 'Hdd', 'Local Hard Drive'], ['boot', 'None', 'Normal Boot']]],
  hpe: null,
  lenovo: null,
};
const MEDIA = {
  dell: ['Virtual Media', [['map', '', 'Connect Virtual Media: Map CD/DVD…'], ['eject', '', 'Disconnect Virtual Media']]],
  hpe: ['Virtual Drives', [['map', '', 'Image File CD/DVD-ROM…'], ['url', '', 'URL CD/DVD-ROM…'], ['eject', '', 'Eject CD/DVD-ROM'],
    ['boot', 'Cd', 'Boot on Next Reset (CD/DVD)']]],
  lenovo: ['Media', [['map', '', 'Mount local media…'], ['url', '', 'Mount remote media…'], ['eject', '', 'Unmount all media'],
    ['boot', 'Cd', 'Boot from virtual CD/DVD once']]],
};
const CLAVIER = { dell: 'Keyboard', hpe: 'Keyboard', lenovo: 'Keyboard' };
const BANDEAU = {
  dell: '— console of the linked VM, presented as the virtual console of a BMC compatible with iDRAC; not affiliated with Dell Technologies.',
  hpe: '— console of the linked VM, presented as the remote console of a BMC compatible with iLO; not affiliated with Hewlett Packard Enterprise.',
  lenovo: '— console of the linked VM, presented as the remote console of a BMC compatible with XClarity Controller; not affiliated with Lenovo.',
  imm2: '— console of the linked VM, presented as the remote control of a BMC compatible with IMM2; not affiliated with Lenovo.',
};

function menu(id, [titre, items]) {
  return `<div class="menu-deroulant" id="${id}"><button>${esc(titre)} ▾</button><div class="liste">${items.map(([ty, v, n]) =>
    `<button data-${ty}="${esc(v)}">${esc(n)}</button>`).join('')}</div></div>`;
}

async function connecter() {
  if (rfb) { try { rfb.disconnect(); } catch (e) { /* déjà fermé */ } rfb = null; }
  $('#ecran').innerHTML = '';
  etat(t('Connecting…'));
  let ticket;
  try { ticket = (await api('POST', '/kbmc/ui/api/console/ticket')).ticket; } catch (e) { etat(e.message, 'etat-ko'); return; }
  const url = `${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/kbmc/ui/console?ticket=${encodeURIComponent(ticket)}`;
  rfb = new RFB($('#ecran'), url, { wsProtocols: ['binary'] });
  rfb.scaleViewport = true;
  rfb.resizeSession = false;
  rfb.focusOnClick = true;
  rfb.addEventListener('connect', () => etat(t('Connected'), 'etat-ok'));
  rfb.addEventListener('disconnect', e => etat(e.detail.clean ? t('Disconnected') : t('Connection lost — use Reconnect'), 'etat-warn'));
  rfb.addEventListener('securityfailure', e => etat(t('Security failure: {0}', e.detail.reason || ''), 'etat-ko'));
}

function barre(f) {
  const K = [['macro', 'cad', 'Ctrl-Alt-Del'], ['macro', 'f1', 'F1'], ['macro', 'f2', 'F2'], ['macro', 'f9', 'F9'],
    ['macro', 'f10', 'F10'], ['macro', 'f11', 'F11'], ['macro', 'f12', 'F12'], ['macro', 'esc', 'Esc']];
  $('#barre').innerHTML = [DEMARRAGE[f] && menu('m-boot', DEMARRAGE[f]), menu('m-power', POUVOIR[f]), menu('m-kbd', [CLAVIER[f], K]),
    menu('m-vm', MEDIA[f]), '<div class="menu-deroulant"><button id="b-cap">Screen Capture</button></div>',
    '<div class="menu-deroulant"><button id="b-full">Full Screen</button></div>',
    '<div class="menu-deroulant"><button id="b-reco">Reconnect</button></div>', '<span class="etat" id="etat">Connecting…</span>'].filter(Boolean).join('');
}

function menus() {
  document.querySelectorAll('.menu-deroulant').forEach(m => {
    const b = m.firstElementChild;
    if (m.querySelector('.liste')) b.onclick = () => { document.querySelectorAll('.menu-deroulant.ouvert').forEach(x => x !== m && x.classList.remove('ouvert')); m.classList.toggle('ouvert'); };
  });
  document.addEventListener('click', e => { if (!e.target.closest('.menu-deroulant')) document.querySelectorAll('.menu-deroulant.ouvert').forEach(m => m.classList.remove('ouvert')); });
  const fermer = () => document.querySelectorAll('.menu-deroulant.ouvert').forEach(m => m.classList.remove('ouvert'));
  document.querySelectorAll('[data-boot]').forEach(b => b.onclick = async () => {
    fermer();
    const c = b.dataset.boot;
    try {
      await api('POST', '/kbmc/ui/api/demarrage', { cible: c, active: 'Once' });
      etat(t('Next boot: {0} (once)', b.textContent), 'etat-ok');
    } catch (e) { etat(e.message, 'etat-ko'); }
  });
  document.querySelectorAll('[data-reset]').forEach(b => b.onclick = async () => {
    fermer();
    if (b.dataset.reset !== 'On' && !confirm(`${b.textContent}?`)) return;
    try { await api('POST', '/kbmc/ui/api/alimentation', { type: b.dataset.reset }); etat(t('{0}: done', b.textContent), 'etat-ok'); setTimeout(connecter, 2500); }
    catch (e) { etat(e.message, 'etat-ko'); }
  });
  const K = { f1: KeyTable.XK_F1, f2: KeyTable.XK_F2, f9: KeyTable.XK_F9, f10: KeyTable.XK_F10, f11: KeyTable.XK_F11, f12: KeyTable.XK_F12, esc: KeyTable.XK_Escape };
  document.querySelectorAll('[data-macro]').forEach(b => b.onclick = () => {
    fermer();
    if (!rfb) return;
    if (b.dataset.macro === 'cad') rfb.sendCtrlAltDel();
    else rfb.sendKey(K[b.dataset.macro]);
  });
  $('#b-cap').onclick = async () => {
    const r = await fetch('/kbmc/ui/api/capture', { headers: { 'X-Auth-Token': jeton } });
    if (!r.ok) return etat(t('Screen capture unavailable'), 'etat-ko');
    const a = document.createElement('a');
    a.href = URL.createObjectURL(await r.blob());
    a.download = `screenshot-${new Date().toISOString().replace(/[:.]/g, '-')}.png`;
    a.click();
  };
  $('#b-full').onclick = () => document.documentElement.requestFullscreen?.();
  $('#b-reco').onclick = connecter;
  document.querySelectorAll('[data-map]').forEach(b => b.onclick = () => { fermer(); $('#dlg-map').showModal(); });
  document.querySelectorAll('[data-url]').forEach(b => b.onclick = () => { fermer(); $('#dlg-url').showModal(); });
  document.querySelectorAll('[data-eject]').forEach(b => b.onclick = async () => {
    fermer();
    try { await api('POST', '/kbmc/ui/api/media', { emplacement: '1', action: 'ejecter' }); etat(t('Virtual Media disconnected'), 'etat-ok'); }
    catch (e) { etat(e.message, 'etat-ko'); }
  });
  $('#b-url-ok').onclick = async ev => {
    const u = $('#url').value.trim();
    if (!u) { ev.preventDefault(); return; }
    try { await api('POST', '/kbmc/ui/api/media', { emplacement: '1', image: u }); etat(t('Remote File Share connection started.'), 'etat-ok'); }
    catch (e) { etat(e.message, 'etat-ko'); }
  };
  $('#b-map-ok').onclick = ev => {
    ev.preventDefault();
    const f = $('#fichier').files[0];
    if (!f) return;
    const x = new XMLHttpRequest();
    x.open('POST', `/kbmc/ui/api/televerser?nom=${encodeURIComponent(f.name)}`);
    x.setRequestHeader('X-Auth-Token', jeton);
    x.setRequestHeader('Content-Type', 'application/octet-stream');
    x.upload.onprogress = e => { if (e.lengthComputable) { $('#prog').style.width = `${Math.round(100 * e.loaded / e.total)}%`; $('#prog-t').textContent = `${Math.round(e.loaded / 1048576)} / ${Math.round(e.total / 1048576)} MB`; } };
    x.onload = () => { $('#prog-t').textContent = x.status === 200 ? t('Mapped: the image is connected to the server as a virtual CD/DVD.') : t('Error: {0}', x.responseText); };
    x.onerror = () => { $('#prog-t').textContent = t('Transfer failed.'); };
    $('#prog-t').textContent = t('Transferring…');
    x.send(f);
  };
}

(async () => {
  if (!jeton) { await charger(); document.body.innerHTML = `<p class="p20">${t('Session expired: log in to the BMC web interface again.')}</p>`; return; }
  const i = await (await fetch('/kbmc/ui/info')).json();
  barre(i.famille);
  $('#bandeau-txt').textContent = BANDEAU[i.id_solution === 'imm2' ? 'imm2' : i.famille];
  await charger();
  observer();
  document.title = t('{0} — Virtual Console (kbmc)', i.nom);
  $('#bandeau-vm').textContent = t('VM: {0}', i.vm);
  menus();
  connecter();
})();
