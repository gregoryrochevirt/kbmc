// kbmc — noyau commun des interfaces web des BMC simulées compatibles iLO, XClarity Controller et IMM2 : appels
// Redfish avec jeton de session, connexion, messages, routeur par fragment, outils d'affichage. Chaque interface
// (static/ilo, static/xcc, static/imm2) déclare ses menus et ses pages et appelle demarrer().

import { t, charger, observer } from '/static/commun/i18n.js';
import { selecteurs, brancherSelecteurs, langue } from '/static/commun/prefs.js';

export { t, selecteurs, brancherSelecteurs };
export const $ = (s, r = document) => r.querySelector(s);
export const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
export const etat = { INFO: {}, jeton: sessionStorage.getItem('kbmc-jeton'), utilisateur: sessionStorage.getItem('kbmc-user') || '', minuterie: null };

export class ErreurApi extends Error {
  constructor(statut, corps) {
    const ext = corps?.error?.['@Message.ExtendedInfo']?.[0];
    super(ext ? `${String(ext.MessageId).split('.').pop()} : ${ext.Message}` : corps?.error?.message || `HTTP ${statut}`);
    this.statut = statut;
  }
}
export async function api(methode, chemin, corps) {
  const h = { 'X-Auth-Token': etat.jeton || '', 'X-Kbmc-Langue': langue() };
  if (corps !== undefined) h['Content-Type'] = 'application/json';
  const r = await fetch(chemin, { method: methode, headers: h, body: corps !== undefined ? JSON.stringify(corps) : undefined });
  if (r.status === 401 && !chemin.startsWith('/redfish/v1/SessionService/Sessions')) { deconnexion(false); throw new ErreurApi(401, null); }
  const d = (r.headers.get('content-type') || '').includes('json') ? await r.json().catch(() => null) : null;
  if (!r.ok) throw new ErreurApi(r.status, d);
  return { donnees: d, entetes: r.headers, statut: r.status };
}
let generation = 0;
export class Abandon extends Error {}
export const get = async p => {
  const g = generation;
  const d = (await api('GET', p)).donnees;
  if (g !== generation) throw new Abandon();
  return d;
};
export const membres = async p => Promise.all(((await get(p)).Members || []).map(x => get(x['@odata.id'])));
export const etatUi = () => get('/kbmc/ui/api/etat').catch(e => { if (e instanceof Abandon) throw e; return { vmedia: {}, notes: [] }; });

export function message(txt, type = '') {
  const m = $('#messages');
  if (!m) return alert(txt);
  const d = document.createElement('div');
  d.className = 'message ' + type;
  d.textContent = txt;
  m.prepend(d);
  setTimeout(() => d.remove(), type === 'erreur' ? 15000 : 7000);
}
export async function action(fn, ok) {
  try { const r = await fn(); if (ok) message(ok, 'ok'); return r; } catch (e) { if (e.statut !== 401) message(e.message, 'erreur'); }
}

// ------------------------------------------------------------------ affichage
export const cv = lignes => `<table class="cv">${lignes.map(([k, v]) => `<tr><th>${esc(k)}</th><td>${v}</td></tr>`).join('')}</table>`;
export const sante = h => h === 'OK' ? `<span class="etat-ok">${t('OK')}</span>` : h === 'Warning' ? `<span class="etat-warn">${t('Degraded')}</span>` : `<span class="etat-ko">${esc(h || t('Unknown'))}</span>`;
export const alim = p => p === 'On' ? `<span class="pastille ok"></span>${t('On')}` : `<span class="pastille off"></span>${t('Off')}`;
export const octets = n => { const u = ['B', 'KB', 'MB', 'GB', 'TB']; let i = 0; n = Number(n); while (n >= 1024 && i < 4) { n /= 1024; i++; } return `${n.toFixed(n < 10 && i ? 2 : 0)} ${u[i]}`; };
export const date = s => s ? esc(String(s).replace('T', ' ').slice(0, 19)) : '';
export const ETAPES_MEDIA = { telechargement: 'downloading', depot: 'uploading to the datastore', montage: 'mounting', erreur: 'error' };
export const mono = v => `<span class="mono">${esc(v)}</span>`;

export function ouvrirConsole() {
  sessionStorage.setItem('kbmc-jeton', etat.jeton);
  window.open('/static/console.html', 'kbmc-console-' + (etat.INFO.nom || ''), 'width=1100,height=860');
}
export function suivre(fragment) {
  clearTimeout(etat.minuterie);
  etat.minuterie = setTimeout(() => { if (location.hash.endsWith(fragment)) rendre(); }, 2000);
}
export function barres() {   // CSP : la largeur des barres de progression est posée par script
  document.querySelectorAll('[data-prog]').forEach(e => { e.style.width = `${e.dataset.prog}%`; });
}

// Média virtuel : bloc d'état et formulaire communs (libellés fournis par l'interface).
export function blocMedia(e, l) {
  const prog = e.progression && e.progression.total ? Math.round(100 * e.progression.lu / e.progression.total) : null;
  const st = e.inserted ? (e.etat === 'connecte' ? `<span class="etat-ok">${esc(t(l.connecte))}</span>`
    : `<span class="etat-warn">${t('Connecting ({0})', esc(t(ETAPES_MEDIA[e.etat] || e.etat || '')))}</span>`) : esc(t(l.libre));
  return `${cv([[l.etat, st], [l.image, esc(e.image || '')]])}
    ${prog !== null && e.etat !== 'connecte' ? `<div class="barre-prog"><div data-prog="${prog}"></div></div>` : ''}
    ${e.erreur ? `<div class="message erreur" data-brut>${esc(e.erreur)}</div>` : ''}`;
}

// Alimentation : menu déroulant [[ResetType, libellé]] → action Redfish ComputerSystem.Reset (ou point d'accès UI).
export function menuAlimentation(id, titre, items) {
  return `<div class="menu-deroulant" id="${id}"><button>${esc(titre)} ▾</button><div class="liste">
    ${items.map(([ty, n]) => `<button data-reset="${ty}">${esc(n)}</button>`).join('')}</div></div>`;
}
export function brancherAlimentation(id, envoyer) {
  const m = $('#' + id);
  m.firstElementChild.onclick = () => m.classList.toggle('ouvert');
  m.querySelectorAll('[data-reset]').forEach(b => b.onclick = async () => {
    m.classList.remove('ouvert');
    const typ = b.dataset.reset;
    if (typ !== 'On' && !confirm(`${b.textContent} ?`)) return;
    await action(() => envoyer(typ), t('{0}: operation successful.', b.textContent));
    setTimeout(rendre, 1500); setTimeout(rendre, 6000);
  });
}

// ------------------------------------------------------------------ connexion
let CONF = null;
async function connexion(ev) {
  ev.preventDefault();
  const u = $('#u').value.trim(), p = $('#p').value;
  try {
    const r = await api('POST', '/redfish/v1/SessionService/Sessions', { UserName: u, Password: p });
    etat.jeton = r.entetes.get('X-Auth-Token');
    sessionStorage.setItem('kbmc-jeton', etat.jeton);
    sessionStorage.setItem('kbmc-session', r.entetes.get('Location'));
    sessionStorage.setItem('kbmc-user', u);
    etat.utilisateur = u;
    location.hash = '#/' + CONF.accueil;
    rendre();
  } catch (e) {
    $('#erreur-connexion').textContent = e.statut === 401 ? t('Login failed: incorrect user name or password.') : e.message;
  }
}
export async function deconnexion(appeler = true) {
  const s = sessionStorage.getItem('kbmc-session');
  if (appeler && s) { try { await api('DELETE', s); } catch (e) { /* session déjà close */ } }
  etat.jeton = null;
  sessionStorage.clear();
  rendre();
}
function pageConnexion() {
  const I = etat.INFO;
  $('#app').innerHTML = `
  <div class="connexion"><div class="carte">
    <h1>${esc(CONF.titreConnexion(I))}</h1>
    <div class="sous-titre">${esc(I.nom || '')} · ${esc(I.modele || '')} · ${esc(CONF.libelleSerie)} ${esc(I.service_tag || '')}</div>
    <form id="f-connexion">
      <label for="u">${esc(CONF.libelleUtilisateur || 'Username')}</label><input id="u" autocomplete="username" required autofocus>
      <label for="p">Password</label><input id="p" type="password" autocomplete="current-password" required>
      <div class="actions"><button type="submit">${esc(CONF.boutonConnexion || 'Log In')}</button></div>
      <div id="erreur-connexion" class="etat-ko mt10"></div>
    </form>
    <div class="actions">${selecteurs()}</div>
  </div></div>`;
  $('#f-connexion').addEventListener('submit', connexion);
  brancherSelecteurs(changementPrefs);
}
function changementPrefs(type) { if (type === 'langue') location.reload(); }

// ------------------------------------------------------------------ squelette et routeur
// CONF.menus : [[groupe, [[route, libellé], …]], …] ; CONF.disposition : 'lateral' (menu à gauche) | 'barre' (menus déroulants).
function squelette(route) {
  const I = etat.INFO;
  const nav = CONF.disposition === 'barre'
    ? `<nav class="menu">${CONF.menus.map(([g, l]) => `<div class="menu-deroulant ${l.some(x => x[0] === route) ? 'actif' : ''}"><button>${esc(g)} ▾</button><div class="liste">${l.map(([r, n]) => `<a href="#/${r}">${esc(n)}</a>`).join('')}</div></div>`).join('')}</nav>`
    : '';
  const lateral = CONF.disposition === 'lateral'
    ? `<nav class="lateral">${CONF.menus.map(([g, l]) => `${g ? `<div class="groupe">${esc(g)}</div>` : ''}${l.map(([r, n]) => `<a href="#/${r}" class="${r === route || route.startsWith(r + '/') ? 'actif' : ''}">${esc(n)}</a>`).join('')}`).join('')}</nav>`
    : '';
  $('#app').innerHTML = `
  <header class="entete">
    <div class="produit">${esc(CONF.titre(I))} <small>${esc(I.modele)} · ${esc(I.nom)}</small></div>
    <div class="droite"><span>${esc(I.licence)} · ${esc(etat.utilisateur)}</span>
      ${selecteurs()}<button id="b-console" class="second">${esc(CONF.boutonConsole)}</button><button id="b-deco">${esc(CONF.boutonDeconnexion || 'Log Out')}</button></div>
  </header>${nav}
  <div class="${lateral ? 'cadre' : ''}">${lateral}
  <main><div id="messages"></div><div id="page"><p class="attente">Loading…</p></div></main></div>`;
  $('#b-deco').onclick = () => deconnexion(true);
  $('#b-console').onclick = ouvrirConsole;
  document.querySelectorAll('nav.menu .menu-deroulant').forEach(m => {
    m.firstElementChild.onclick = () => { document.querySelectorAll('.menu-deroulant.ouvert').forEach(x => x !== m && x.classList.remove('ouvert')); m.classList.toggle('ouvert'); };
  });
  brancherSelecteurs(changementPrefs);
}
export function onglets(liste, route) {
  return `<div class="onglets">${liste.map(([r, n]) => `<a href="#/${r}" class="${r === route ? 'actif' : ''}">${esc(n)}</a>`).join('')}</div>`;
}

export async function rendre() {
  clearTimeout(etat.minuterie);
  generation++;
  if (!etat.jeton) return pageConnexion();
  const route = (location.hash.replace(/^#\//, '') || CONF.accueil).replace(/\/$/, '');
  const r = CONF.pages[route] ? route : CONF.accueil;
  squelette(r);
  try { await CONF.pages[r](r); } catch (e) { if (!(e instanceof Abandon) && e.statut !== 401) $('#page').innerHTML = `<div class="message erreur">${esc(e.message)}</div>`; }
}

export async function demarrer(conf) {
  CONF = conf;
  await charger();
  observer();
  etat.INFO = await (await fetch('/kbmc/ui/info')).json();
  document.title = t('{0} — {1} (kbmc)', etat.INFO.nom, etat.INFO.solution);
  $('#lien-apropos').href = etat.INFO.admin || '#';
  $('#bandeau-vm').textContent = t('VM: {0}', etat.INFO.vm);
  window.addEventListener('hashchange', rendre);
  document.addEventListener('click', e => { if (!e.target.closest('.menu-deroulant')) document.querySelectorAll('.menu-deroulant.ouvert').forEach(m => m.classList.remove('ouvert')); });
  rendre();
}
