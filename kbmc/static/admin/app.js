// kbmc — interface d'administration de l'appliance (français / anglais, thème Auto / Clair / Sombre).
import { langue as langueCourante, selecteurs, brancherSelecteurs, suivreSysteme, themeEffectif } from '/static/commun/prefs.js';
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
let csrf = '', moi = null, PUB = {};
let langue = langueCourante();

const T = {
  fr: {
    connexion: 'Connexion', utilisateur: 'Utilisateur', mdp: 'Mot de passe', totp: 'Code TOTP (application d\'authentification)',
    entrer: 'Se connecter', deconnexion: 'Déconnexion', installation: 'Installation', code: 'Code d\'installation (affiché sur la console de l\'appliance)',
    nouveau_mdp: 'Mot de passe du compte admin (12 caractères au moins)', confirmer: 'Confirmation', valider: 'Valider',
    tableau: 'Tableau de bord', bmcs: 'BMC simulées', nouvelle: 'Nouvelle BMC', hyperviseurs: 'Hyperviseurs', medias: 'Cache de médias',
    requetes: 'Journal des requêtes', audit: 'Audit', config: 'Fichier de configuration', comptes: 'Comptes', schema: 'Schémas',
    exploitation: 'Exploitation', administration: 'Administration', aucune_bmc: 'Aucune BMC simulée. Déclarez un hyperviseur puis lancez l\'assistant.',
    vm: 'VM liée', ip: 'IP dédiée', alim: 'Alimentation', ouvrir: 'Ouvrir l\'interface de la BMC', modifier: 'Modifier', supprimer: 'Supprimer',
    ecoutes: 'Écoutes', media: 'Média virtuel', aucun: 'aucun', enregistrer: 'Enregistrer', annuler: 'Annuler',
    adresse: 'Adresse (nom DNS ou IP)', port: 'Port', empreinte: 'Empreinte SHA-256 du certificat', lire_empreinte: 'Lire l\'empreinte',
    prefixe: 'Préfixe obligatoire des noms de VM (périmètre)', hotes: 'Hôtes autorisés (séparés par des virgules)', centres: 'Centres de données autorisés',
    datastore: 'Datastore du cache de médias', identifiant: 'Identifiant', privileges: 'Privilèges manquants', aucun_manque: 'aucun',
    etape1: '1. Solution BMC', etape2: '2. VM de l\'inventaire', etape3: '3. IP dédiée et certificat', suivant: 'Suivant', precedent: 'Précédent',
    solution: 'Solution simulée', modele: 'Modèle de serveur', licence: 'Licence', firmware: 'Version du micrologiciel', sans_media: 'sans média virtuel ni console',
    service_tag: 'Numéro de série (Service Tag)', hyperviseur: 'Hyperviseur', choisir_vm: 'Choisissez la VM qui jouera le serveur physique',
    nom_dns: 'Nom DNS de la BMC', passerelle: 'Passerelle', verifier: 'Vérifier que l\'adresse est libre', libre: 'adresse libre', occupee: 'adresse occupée',
    certificat: 'Certificat', autosigne: 'Auto-signé généré par kbmc (CN = nom DNS, SAN = IP)', importer: 'Importer un certificat et sa clé (PEM)',
    compte_root: 'Compte administrateur de la BMC', creer: 'Créer la BMC simulée', sol: 'Port série réseau de la VM (SOL, facultatif)',
    taille: 'Taille', source: 'Source', utilise: 'Dernière utilisation', purger: 'Purger', occupation: 'Occupation',
    non_impl: 'Requêtes non implémentées seulement', synthese: 'Synthèse des requêtes non implémentées', date: 'Date', proto: 'Protocole',
    client: 'Client', requete: 'Requête', statut: 'Statut', outil: 'Outil', acteur: 'Acteur', action: 'Action', cible: 'Cible', detail: 'Détail',
    exporter: 'Exporter', phrase: 'Phrase de passe pour inclure les secrets chiffrés (facultatif, 12 caractères au moins)',
    importer_cfg: 'Importer un fichier de configuration', apercu: 'Aperçu des différences', appliquer: 'Appliquer', fichier: 'Fichier',
    aucune_diff: 'Aucune différence.', sections: 'Sections modifiées', avant: 'Avant', apres: 'Après', chemin: 'Chemin',
    mon_compte: 'Mon compte', changer_mdp: 'Changer de mot de passe', actuel: 'Mot de passe actuel', activer_totp: 'Activer le second facteur TOTP',
    retirer_totp: 'Retirer le second facteur', totp_actif: 'Second facteur actif', scanner: 'Scannez ce code dans l\'application d\'authentification puis saisissez le code affiché.',
    autres_comptes: 'Comptes locaux', role: 'Rôle', ajouter: 'Ajouter', fait: 'Fait.', confirmer_suppr: 'Supprimer définitivement ?',
    schema_intro: 'Schémas dessinés avec les valeurs réelles de l\'appliance (état des VM relu à l\'affichage).', rafraichir: 'Rafraîchir',
    pied: 'kbmc — simulateur de BMC, logiciel libre (AGPL-3.0-or-later). Les noms de produits cités décrivent une compatibilité ; kbmc n\'est affilié à aucun éditeur.',
    unites: 'o Kio Mio Gio Tio', firmware_vm: 'Micrologiciel', cle_privee: 'Clé privée (PEM)', datastores: 'Datastores',
    schema_json: 'Schéma JSON', secrets_manquants: 'Secrets manquants',
    erreurs: 'Erreurs récentes du service', services: 'Services', on: 'allumée', off: 'éteinte', inconnu: 'inconnu',
    mdp_differents: 'Les deux mots de passe diffèrent.', session_expiree: 'Session expirée : reconnectez-vous.',
    media_telechargement: 'téléchargement', media_depot: 'dépôt sur le datastore', media_montage: 'montage', media_erreur: 'erreur',
    ports_releve: 'Relevé interne des ports en écoute', ports_releve_p: 'Sockets en écoute relevées dans l\'appliance à l\'ouverture de la page, comparées aux ports du tableau (adresses de bouclage exclues). Lecture seule.',
    rafraichir_releve: 'Relever', releve_conforme: 'Conforme au tableau des ports', releve_manquants: 'Attendus mais absents', releve_inattendus: 'En écoute hors du tableau', processus: 'Processus', adresse_locale: 'Adresse locale',
    ports: 'Ports', a_propos: 'À propos', service: 'Service', ports_intro: 'Flux réseau de l\'appliance, relevés dans le code et contrôlés sur l\'appliance (ss -tulpn). Trait plein : TCP ; tirets : UDP. Chaque flèche va de l\'initiateur de la connexion vers le port d\'écoute.',
    ports_modes: 'Modes de déploiement', ports_flux: 'Tableau des flux', ports_ouverts: 'Ports ouverts actuellement par le pare-feu de l\'appliance',
    ports_annexe: 'Annexe : règles de pare-feu', ports_annexe_p: 'Règles prêtes à copier pour un pare-feu placé entre la zone des outils, l\'appliance et la zone des hyperviseurs. Adapter les adresses ; retirer les lignes des flux facultatifs non utilisés.',
    nftables: 'nftables', generique: 'Table générique', copier: 'Copier', copie: 'Copié.',
    ap_desc: 'Simulateur de BMC : fait passer des machines virtuelles pour des serveurs physiques, chacune avec sa BMC sur une IP dédiée.',
    ap_version: 'Version', ap_ova: 'Appliance (OVA)', ap_construite: 'construite le {0}', ap_auteurs: 'Auteurs', ap_licence: 'Licence',
    ap_licence_lien: 'texte complet de la licence', ap_source: 'Code source', ap_source_lien: 'archive du code source de cette version',
    ap_source_aide: 'AGPL-3.0, article 13 : le code source correspondant de la version en service est fourni par l\'appliance elle-même.',
    ap_slogan: 'L\'intelligence artificielle est formidable, ne lui faites pas confiance.',
    ap_slogan_detail: 'kbmc a été écrit avec l\'aide d\'une IA : malgré tous ses talents, elle se trompe parfois, exactement comme les humains. Vérifiez vos sauvegardes 😊',
    ap_retour: 'Retour', ap_non_affil: 'Les noms de produits cités décrivent une compatibilité ; kbmc n\'est affilié à aucun éditeur et ne reprend ni leurs logos, ni leurs images, ni leur code.',
  },
  en: {
    connexion: 'Sign in', utilisateur: 'User', mdp: 'Password', totp: 'TOTP code (authenticator app)', entrer: 'Sign in', deconnexion: 'Sign out',
    installation: 'Setup', code: 'Setup code (shown on the appliance console)', nouveau_mdp: 'Password of the admin account (at least 12 characters)',
    confirmer: 'Confirm', valider: 'Submit', tableau: 'Dashboard', bmcs: 'Simulated BMCs', nouvelle: 'New BMC', hyperviseurs: 'Hypervisors',
    medias: 'Media cache', requetes: 'Request log', audit: 'Audit', config: 'Configuration file', comptes: 'Accounts', schema: 'Diagrams',
    exploitation: 'Operations', administration: 'Administration', aucune_bmc: 'No simulated BMC yet. Declare a hypervisor, then run the wizard.',
    vm: 'Linked VM', ip: 'Dedicated IP', alim: 'Power', ouvrir: 'Open the BMC interface', modifier: 'Edit', supprimer: 'Delete',
    ecoutes: 'Listeners', media: 'Virtual media', aucun: 'none', enregistrer: 'Save', annuler: 'Cancel',
    adresse: 'Address (DNS name or IP)', port: 'Port', empreinte: 'Certificate SHA-256 fingerprint', lire_empreinte: 'Read fingerprint',
    prefixe: 'Mandatory VM name prefix (scope)', hotes: 'Allowed hosts (comma separated)', centres: 'Allowed datacenters',
    datastore: 'Media cache datastore', identifiant: 'Identifier', privileges: 'Missing privileges', aucun_manque: 'none',
    etape1: '1. BMC solution', etape2: '2. Inventory VM', etape3: '3. Dedicated IP and certificate', suivant: 'Next', precedent: 'Back',
    solution: 'Simulated solution', modele: 'Server model', licence: 'License', firmware: 'Firmware version', sans_media: 'no virtual media or console',
    service_tag: 'Serial number (Service Tag)', hyperviseur: 'Hypervisor', choisir_vm: 'Pick the VM that will play the physical server',
    nom_dns: 'BMC DNS name', passerelle: 'Gateway', verifier: 'Check that the address is free', libre: 'address free', occupee: 'address in use',
    certificat: 'Certificate', autosigne: 'Self-signed, generated by kbmc (CN = DNS name, SAN = IP)', importer: 'Import a certificate and its key (PEM)',
    compte_root: 'BMC administrator account', creer: 'Create the simulated BMC', sol: 'VM network serial port (SOL, optional)',
    taille: 'Size', source: 'Source', utilise: 'Last used', purger: 'Purge', occupation: 'Usage',
    non_impl: 'Unimplemented requests only', synthese: 'Unimplemented requests summary', date: 'Date', proto: 'Protocol',
    client: 'Client', requete: 'Request', statut: 'Status', outil: 'Tool', acteur: 'Actor', action: 'Action', cible: 'Target', detail: 'Detail',
    exporter: 'Export', phrase: 'Passphrase to include encrypted secrets (optional, at least 12 characters)',
    importer_cfg: 'Import a configuration file', apercu: 'Preview differences', appliquer: 'Apply', fichier: 'File',
    aucune_diff: 'No differences.', sections: 'Changed sections', avant: 'Before', apres: 'After', chemin: 'Path',
    mon_compte: 'My account', changer_mdp: 'Change password', actuel: 'Current password', activer_totp: 'Enable TOTP second factor',
    retirer_totp: 'Remove second factor', totp_actif: 'Second factor enabled', scanner: 'Scan this code with the authenticator app, then type the code it shows.',
    autres_comptes: 'Local accounts', role: 'Role', ajouter: 'Add', fait: 'Done.', confirmer_suppr: 'Delete permanently?',
    schema_intro: 'Diagrams drawn with the live values of the appliance (VM state read when displayed).', rafraichir: 'Refresh',
    pied: 'kbmc — BMC simulator, free software (AGPL-3.0-or-later). Product names describe compatibility only; kbmc is not affiliated with any vendor.',
    unites: 'B KiB MiB GiB TiB', firmware_vm: 'Firmware', cle_privee: 'Private key (PEM)', datastores: 'Datastores',
    schema_json: 'JSON Schema', secrets_manquants: 'Missing secrets',
    erreurs: 'Recent service errors', services: 'Services', on: 'on', off: 'off', inconnu: 'unknown',
    mdp_differents: 'The two passwords differ.', session_expiree: 'Session expired: sign in again.',
    media_telechargement: 'downloading', media_depot: 'uploading to the datastore', media_montage: 'mounting', media_erreur: 'error',
    ports_releve: 'Internal listing of listening ports', ports_releve_p: 'Listening sockets read inside the appliance when the page opens, compared with the ports of the table (loopback addresses excluded). Read only.',
    rafraichir_releve: 'Read again', releve_conforme: 'Matches the port table', releve_manquants: 'Expected but missing', releve_inattendus: 'Listening outside the table', processus: 'Process', adresse_locale: 'Local address',
    ports: 'Ports', a_propos: 'About', service: 'Service', ports_intro: 'Network flows of the appliance, taken from the code and checked on the appliance (ss -tulpn). Solid line: TCP; dashes: UDP. Each arrow goes from the side that opens the connection to the listening port.',
    ports_modes: 'Deployment modes', ports_flux: 'Flow table', ports_ouverts: 'Ports currently opened by the appliance firewall',
    ports_annexe: 'Appendix: firewall rules', ports_annexe_p: 'Ready-to-copy rules for a firewall placed between the tools zone, the appliance and the hypervisor zone. Adjust the addresses; remove the lines of optional flows you do not use.',
    nftables: 'nftables', generique: 'Generic table', copier: 'Copy', copie: 'Copied.',
    ap_desc: 'BMC simulator: makes virtual machines look like physical servers, each with its own BMC on a dedicated IP.',
    ap_version: 'Version', ap_ova: 'Appliance (OVA)', ap_construite: 'built on {0}', ap_auteurs: 'Authors', ap_licence: 'License',
    ap_licence_lien: 'full license text', ap_source: 'Source code', ap_source_lien: 'source code archive of this version',
    ap_source_aide: 'AGPL-3.0, section 13: the corresponding source code of the running version is provided by the appliance itself.',
    ap_slogan: 'Artificial intelligence is amazing — don\'t trust it.',
    ap_slogan_detail: 'kbmc was written with the help of an AI: for all its talents, it sometimes gets things wrong, exactly like humans do. Check your backups 😊',
    ap_retour: 'Back', ap_non_affil: 'Product names describe compatibility only; kbmc is not affiliated with any vendor and uses none of their logos, images or code.',
  },
};
const t = (k, ...a) => String(T[langue][k] ?? k).replace(/\{(\d)\}/g, (_, i) => a[i] ?? '');

async function api(m, p, c, brut = false) {
  const h = { 'X-Kbmc': csrf, 'X-Kbmc-Langue': langue };
  if (c !== undefined) h['Content-Type'] = 'application/json';
  const r = await fetch(p, { method: m, headers: h, body: c !== undefined ? JSON.stringify(c) : undefined, credentials: 'same-origin' });
  if (brut) { if (!r.ok) throw new Error((await r.json().catch(() => ({}))).erreur || `HTTP ${r.status}`); return r; }
  const d = await r.json().catch(() => ({}));
  if (r.status === 401 && !p.startsWith('/api/connexion')) { moi = null; rendre(); throw new Error(d.erreur || t('session_expiree')); }
  if (!r.ok) { const e = new Error(d.erreur || `HTTP ${r.status}`); e.donnees = d; e.statut = r.status; throw e; }
  return d;
}
function message(txt, type = '') {
  const m = $('#messages'); if (!m) return alert(txt);
  const d = document.createElement('div'); d.className = 'message ' + type; d.textContent = txt; m.prepend(d);
  setTimeout(() => d.remove(), type === 'erreur' ? 15000 : 6000);
}
async function essai(fn, ok) { try { const r = await fn(); if (ok) message(ok, 'ok'); return r; } catch (e) { message(e.message, 'erreur'); return undefined; } }
const date = ts => ts ? new Date(ts * 1000).toLocaleString(langue === 'fr' ? 'fr-FR' : 'en-GB') : '';
const octets = n => { const u = t('unites').split(' '); let i = 0; n = Number(n || 0); while (n >= 1024 && i < 4) { n /= 1024; i++; } return `${n.toFixed(i ? 1 : 0)} ${u[i]}`; };
const lu = id => $('#' + id).value.trim();

// ------------------------------------------------------------------ connexion / installation
function pageConnexion() {
  $('#app').innerHTML = `<div class="connexion"><div class="carte"><h1>kbmc</h1><div class="sous-titre">${esc(PUB.nom)} · ${esc(PUB.version)}</div>
    ${PUB.installation ? `<h2>${t('installation')}</h2><form id="f"><label>${t('code')}</label><input id="code" required autofocus>
      <label>${t('nouveau_mdp')}</label><input id="m1" type="password" autocomplete="new-password" required>
      <label>${t('confirmer')}</label><input id="m2" type="password" autocomplete="new-password" required>
      <div class="actions"><button>${t('valider')}</button></div><div id="err" class="etat-ko"></div></form>`
    : `<form id="f"><label>${t('utilisateur')}</label><input id="u" autocomplete="username" required autofocus value="admin">
      <label>${t('mdp')}</label><input id="p" type="password" autocomplete="current-password" required>
      <div id="bloc-totp" hidden><label>${t('totp')}</label><input id="o" inputmode="numeric" autocomplete="one-time-code"></div>
      <div class="actions"><button>${t('entrer')}</button></div><div id="err" class="etat-ko"></div></form>`}
    <div class="actions">${selecteurs()}</div></div></div>`;
  brancherSelecteurs(changementPrefs);
  $('#f').onsubmit = async ev => {
    ev.preventDefault();
    try {
      if (PUB.installation) {
        if (lu('m1') !== lu('m2')) throw new Error(t('mdp_differents'));
        await api('POST', '/api/installation', { code: lu('code'), mot_de_passe: $('#m1').value });
        PUB.installation = false; return pageConnexion();
      }
      const r = await fetch('/api/connexion', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Kbmc-Langue': langue },
        body: JSON.stringify({ utilisateur: lu('u'), mot_de_passe: $('#p').value, totp: $('#o').value }) });
      const d = await r.json();
      if (d.totp_requis) { $('#bloc-totp').hidden = false; $('#o').focus(); return; }
      if (!r.ok) throw new Error(d.erreur);
      csrf = d.csrf; moi = await api('GET', '/api/moi'); location.hash = '#/tableau'; rendre();
    } catch (e) { $('#err').textContent = e.message; }
  };
}

// ------------------------------------------------------------------ squelette
const NAV = [['exploitation'], ['tableau'], ['bmcs'], ['nouvelle'], ['medias'], ['requetes'], ['schema'], ['ports'],
  ['administration'], ['hyperviseurs'], ['config'], ['comptes'], ['audit'], ['a-propos']];
function squelette(route) {
  $('#app').innerHTML = `<header class="entete"><div class="produit">kbmc <small>${esc(PUB.nom)} · ${esc(PUB.version)}</small></div>
    <div class="droite"><span>${esc(moi.utilisateur)} (${esc(moi.role)})</span>${selecteurs()}
    <button id="b-deco">${t('deconnexion')}</button></div></header>
    <div class="cote"><nav>${NAV.map(([k]) => ['exploitation', 'administration'].includes(k) ? `<div class="sep">${t(k)}</div>`
      : `<a href="#/${k}" class="${route === k ? 'actif' : ''}">${t(k.replace('-', '_'))}</a>`).join('')}</nav>
    <main><div id="messages"></div><div id="page"><p class="attente">…</p></div></main></div>`;
  $('#b-deco').onclick = async () => { await api('POST', '/api/deconnexion').catch(() => 0); moi = null; rendre(); };
  brancherSelecteurs(changementPrefs);
}
// Langue : nouveau rendu ; thème : les CSS suivent seules, les schémas (SVG générés) sont redemandés.
function changementPrefs(type) {
  if (type === 'langue') langue = langueCourante();
  if (type === 'langue' || AVEC_SVG.test(location.hash || '#/')) rendre();
}
const AVEC_SVG = /^#\/(tableau|schema|ports)?$/;
suivreSysteme(() => { if (AVEC_SVG.test(location.hash || '#/')) rendre(); });

const P = {};
const etatAlim = a => a === 'On' ? `<span class="pastille ok"></span>${t('on')}` : a === 'Off' ? `<span class="pastille off"></span>${t('off')}` : t('inconnu');

P.tableau = async () => {
  const e = await api('GET', '/api/etat');
  $('#page').innerHTML = `<h1>${t('tableau')}</h1>
    <div class="grille"><div class="carte"><h2>kbmc</h2><table class="cv">
      <tr><th>Administration</th><td>${esc(location.origin)}/</td></tr>
      <tr><th>${t('hyperviseurs')}</th><td>${e.hyperviseurs.map(h => esc(h.adresse)).join(', ') || '—'}</td></tr>
      <tr><th>${t('bmcs')}</th><td>${e.bmcs.length}</td></tr>
      <tr><th>${t('medias')}</th><td>${octets(e.cache.utilise)} / ${octets(e.cache.libre)} libres</td></tr></table></div>
    ${e.erreurs.length ? `<div class="carte"><h2>${t('erreurs')}</h2><table>${e.erreurs.slice().reverse().map(x => `<tr><td>${date(x.ts)}</td><td>${esc(x.objet)}</td><td>${esc(x.message)}</td></tr>`).join('')}</table></div>` : ''}</div>
    <h2>${t('bmcs')}</h2>${cartesBmc(e.bmcs)}
    <h2 class="mt20">${t('schema')}</h2><div class="schema"><img alt="" src="/api/schemas/liaisons.svg?langue=${langue}&amp;theme=${themeEffectif()}&amp;t=${Date.now()}"></div>`;
  brancherCartes();
};
function cartesBmc(l) {
  if (!l.length) return `<div class="message">${t('aucune_bmc')}</div>`;
  return `<div class="cartes-bmc">${l.map(b => `<div class="carte"><h2>${esc(b.id)} — ${esc(b.solution)} · ${esc(b.modele)}</h2>
    <table class="cv"><tr><th>${t('ip')}</th><td>${esc(b.ip)} <span class="sous">(${esc(b.nom)})</span></td></tr>
    <tr><th>${t('vm')}</th><td>${esc(b.vm)}</td></tr><tr><th>${t('alim')}</th><td id="alim-${esc(b.id)}">${etatAlim(b.alimentation)}</td></tr>
    <tr><th>${t('licence')}</th><td>${esc(b.licence)}</td></tr><tr><th>${t('media')}</th><td>${esc(b.media || t('aucun'))}${b.media_etat && b.media_etat !== 'connecte' && b.media_etat !== 'deconnecte' ? ` (${esc(t('media_' + b.media_etat))})` : ''}</td></tr>
    <tr><th>${t('ecoutes')}</th><td>${['https', 'ssh', 'ipmi'].map(k => `<span class="badge ${b.ecoutes[k] ? 'ok' : 'ko'}">${k.toUpperCase()} ${b.ecoutes[k] || '—'}</span>`).join(' ')}</td></tr></table>
    <div class="actions"><a class="bouton" target="_blank" rel="noopener" href="https://${esc(b.ecoutes.ip || b.ip.split('/')[0])}${b.ecoutes.https && b.ecoutes.https !== 443 ? ':' + b.ecoutes.https : ''}/">${t('ouvrir')}</a>
    <button class="second" data-rafr="${esc(b.id)}">${t('rafraichir')}</button>${moi.role === 'admin' ? `<button class="second" data-mod="${esc(b.id)}">${t('modifier')}</button>` : ''}</div></div>`).join('')}</div>`;
}
function brancherCartes() {
  $$('[data-rafr]').forEach(x => x.onclick = async () => { const r = await essai(() => api('POST', `/api/bmcs/${x.dataset.rafr}/rafraichir`)); if (r) $(`#alim-${x.dataset.rafr}`).innerHTML = etatAlim(r.alimentation); });
  $$('[data-mod]').forEach(x => x.onclick = () => { location.hash = `#/bmc/${x.dataset.mod}`; });
}
P.bmcs = async () => { const e = await api('GET', '/api/etat'); $('#page').innerHTML = `<h1>${t('bmcs')}</h1>${cartesBmc(e.bmcs)}`; brancherCartes(); };

P.bmc = async id => {
  const e = await api('GET', '/api/etat');
  const b = e.bmcs.find(x => x.id === id);
  if (!b) { $('#page').textContent = '?'; return; }
  const p = await api('GET', `/api/bmcs/proposition?solution=${encodeURIComponent(b.id_solution)}`);
  $('#page').innerHTML = `<h1>${esc(b.id)} — ${esc(b.solution)}</h1><div class="carte"><div class="ligne-champs">
    <div><label>${t('modele')}</label><select id="mo">${p.modeles.map(m => `<option ${m === b.modele ? 'selected' : ''}>${esc(m)}</option>`).join('')}</select></div>
    <div><label>${t('licence')}</label><select id="li">${p.licences.map(l => `<option value="${esc(l.id)}" ${l.id === b.licence ? 'selected' : ''}>${esc(l.nom)}</option>`).join('')}</select></div>
    <div><label>${t('firmware')}</label><input id="fw" value="${esc(b.firmware)}"></div>
    <div><label>${t('ip')}</label><input id="ad" value="${esc(b.ip)}"></div><div><label>${t('nom_dns')}</label><input id="no" value="${esc(b.nom)}"></div>
    <div><label>${t('compte_root')} — ${t('mdp')}</label><input id="mr" type="password" autocomplete="new-password"></div></div>
    <div class="actions"><button id="b-ok">${t('enregistrer')}</button><button class="danger" id="b-suppr">${t('supprimer')}</button></div></div>`;
  $('#b-ok').onclick = async () => {
    const c = { modele: lu('mo'), licence: lu('li'), firmware: lu('fw') };
    if (lu('ad') !== b.ip) c.adresse = lu('ad');
    if (lu('no') !== b.nom) c.nom = lu('no');
    if ($('#mr').value) c.mot_de_passe_root = $('#mr').value;
    if (await essai(() => api('PATCH', `/api/bmcs/${id}`, c), t('fait'))) location.hash = '#/bmcs';
  };
  $('#b-suppr').onclick = async () => { if (confirm(t('confirmer_suppr')) && await essai(() => api('DELETE', `/api/bmcs/${id}`), t('fait'))) location.hash = '#/bmcs'; };
};

// ------------------------------------------------------------------ assistant
const A = { etape: 1 };
P.nouvelle = async () => {
  const e = await api('GET', '/api/etat');
  if (!e.hyperviseurs.length) { $('#page').innerHTML = `<h1>${t('nouvelle')}</h1><div class="message">${t('aucune_bmc')}</div>`; return; }
  if (!A.prop || A.prop.solution !== (A.solution || 'idrac9')) A.prop = await api('GET', `/api/bmcs/proposition?solution=${encodeURIComponent(A.solution || 'idrac9')}`);
  A.hyp ||= e.hyperviseurs[0].id;
  const ent = `<h1>${t('nouvelle')}</h1><div class="etapes">${[1, 2, 3].map(n => `<span class="${A.etape === n ? 'actif' : ''}">${t('etape' + n)}</span>`).join('')}</div>`;
  if (A.etape === 1) {
    const p = A.prop;
    $('#page').innerHTML = ent + `<div class="carte"><div class="ligne-champs">
      <div><label>${t('solution')}</label><select id="so">${p.solutions.map(x => `<option value="${esc(x.id)}" ${x.id === p.solution ? 'selected' : ''}>${esc(x.editeur)} ${esc(x.nom)}</option>`).join('')}</select></div>
      <div><label>${t('modele')}</label><select id="mo">${p.modeles.map(m => `<option ${m === (A.modele || p.model) ? 'selected' : ''}>${esc(m)}</option>`).join('')}</select></div>
      <div><label>${t('licence')}</label><select id="li">${p.licences.map(l => `<option value="${esc(l.id)}" ${l.id === (A.licence || p.license) ? 'selected' : ''}>${esc(l.nom)}${l.media ? '' : ` (${esc(t('sans_media'))})`}</option>`).join('')}</select></div>
      <div><label>${t('firmware')}</label><input id="fw" value="${esc(A.firmware || p.firmware)}"></div>
      <div><label>${t('service_tag')}</label><input id="st" value="${esc(A.service_tag || p.service_tag)}" maxlength="${p.serie_long}"></div></div>
      <div class="actions"><button id="b-s">${t('suivant')}</button></div></div>`;
    $('#so').onchange = () => { ['modele', 'licence', 'firmware', 'service_tag', 'nom', 'utilisateur'].forEach(k => delete A[k]); A.solution = lu('so'); P.nouvelle(); };
    $('#b-s').onclick = () => { Object.assign(A, { solution: lu('so'), modele: lu('mo'), licence: lu('li'), firmware: lu('fw'), service_tag: lu('st').toUpperCase(), etape: 2 }); P.nouvelle(); };
  } else if (A.etape === 2) {
    $('#page').innerHTML = ent + `<div class="carte"><label>${t('hyperviseur')}</label><select id="hy">${e.hyperviseurs.map(h => `<option ${h.id === A.hyp ? 'selected' : ''} value="${esc(h.id)}">${esc(h.id)} — ${esc(h.adresse)}</option>`).join('')}</select>
      <p>${t('choisir_vm')}</p><div id="inv" class="attente">…</div>
      <div class="actions"><button class="second" id="b-p">${t('precedent')}</button><button id="b-s" disabled>${t('suivant')}</button></div></div>`;
    $('#hy').onchange = () => { A.hyp = lu('hy'); A.vm = null; P.nouvelle(); };
    $('#b-p').onclick = () => { A.etape = 1; P.nouvelle(); };
    $('#b-s').onclick = () => { A.etape = 3; P.nouvelle(); };
    const inv = await essai(() => api('GET', `/api/hyperviseurs/${A.hyp}/inventaire`));
    if (!inv) return;
    $('#inv').className = '';
    $('#inv').innerHTML = `<table><tr><th>VM</th><th>${t('hotes')}</th><th>${t('alim')}</th><th>${t('firmware_vm')}</th><th>vCPU</th><th>RAM</th><th>CD</th><th>BMC</th></tr>
      ${inv.vms.map(v => `<tr class="cliquable ${v.nom === A.vm ? 'choisie' : ''}" data-vm="${esc(v.nom)}" data-bmc="${esc(v.bmc || '')}"><td>${esc(v.nom)}</td><td>${esc(v.hote)}</td><td>${esc(v.alimentation)}</td><td>${esc(v.firmware)}</td><td>${v.vcpu}</td><td>${Math.round(v.memoire_mo / 1024)} Go</td><td>${v.cd ? '✓' : '—'}</td><td>${esc(v.bmc || '')}</td></tr>`).join('')}</table>`;
    $$('[data-vm]').forEach(r => r.onclick = () => { if (r.dataset.bmc) return; A.vm = r.dataset.vm; $$('[data-vm]').forEach(x => x.classList.toggle('choisie', x === r)); $('#b-s').disabled = false; });
    if (A.vm) $('#b-s').disabled = false;
  } else {
    const p = A.prop;
    A.id ||= A.vm.replace(/^[^a-z0-9]+/i, '').toLowerCase().replace(/[^a-z0-9-]/g, '-').slice(0, 30);
    $('#page').innerHTML = ent + `<div class="carte"><div class="ligne-champs">
      <div><label>${t('identifiant')}</label><input id="id" value="${esc(A.id)}"></div>
      <div><label>${t('ip')} (CIDR)</label><input id="ad" value="${esc(A.adresse || p.ip_proposee || '')}"></div>
      <div><label>${t('passerelle')}</label><input id="gw" value="${esc(A.passerelle || '')}"></div>
      <div><label>${t('nom_dns')}</label><input id="no" value="${esc(A.nom || (A.id + p.suffixe))}"></div></div>
      <div class="actions"><button class="second" id="b-v">${t('verifier')}</button><span id="v-res"></span></div>
      <h2 class="mt18">${t('certificat')}</h2>
      <label><input type="radio" name="ce" value="auto" checked class="mw0"> ${t('autosigne')}</label>
      <label><input type="radio" name="ce" value="imp" class="mw0"> ${t('importer')}</label>
      <div id="imp" hidden><label>PEM</label><textarea id="crt" rows="5" cols="70"></textarea><label>${t('cle_privee')}</label><textarea id="key" rows="5" cols="70"></textarea></div>
      <h2 class="mt18">${t('compte_root')}</h2><div class="ligne-champs">
      <div><label>${t('utilisateur')}</label><input id="ur" value="${esc(A.utilisateur || p.utilisateur)}" maxlength="${p.user_max}"></div>
      <div><label>${t('mdp')} (1-20)</label><input id="mr" value="${esc(p.mot_de_passe)}" maxlength="20"></div>
      <div><label>${t('sol')}</label><input id="sp" type="number" min="1024" max="65535"></div></div>
      <div class="actions"><button class="second" id="b-p">${t('precedent')}</button><button id="b-c">${t('creer')}</button></div></div>`;
    $$('[name=ce]').forEach(r => r.onchange = () => { $('#imp').hidden = $('[name=ce]:checked').value !== 'imp'; });
    $('#b-p').onclick = () => { A.etape = 2; P.nouvelle(); };
    $('#b-v').onclick = async () => { const r = await essai(() => api('POST', '/api/bmcs/verifier-ip', { adresse: lu('ad') })); if (r) $('#v-res').innerHTML = r.libre ? `<span class="etat-ok">${t('libre')}</span>` : `<span class="etat-ko">${t('occupee')} : ${esc(r.raison)}</span>`; };
    $('#b-c').onclick = async () => {
      const c = { id: lu('id'), solution: A.solution || 'idrac9', modele: A.modele, licence: A.licence, firmware: A.firmware, service_tag: A.service_tag,
        hyperviseur: A.hyp, vm: A.vm, adresse: lu('ad'), passerelle: lu('gw'), nom: lu('no'), utilisateur: lu('ur'), mot_de_passe: $('#mr').value,
        sol_port: $('#sp').value ? Number($('#sp').value) : null };
      if ($('[name=ce]:checked').value === 'imp') { c.certificat = $('#crt').value; c.cle = $('#key').value; }
      const v = await essai(() => api('POST', '/api/bmcs/verifier-ip', { adresse: c.adresse }));
      if (!v) return;
      if (!v.libre && !confirm(`${t('occupee')} : ${v.raison}`)) return;
      const r = await essai(() => api('POST', '/api/bmcs', c), t('fait'));
      if (r) { if (r.avertissement) message(r.avertissement, 'erreur'); Object.keys(A).forEach(k => delete A[k]); A.etape = 1; location.hash = '#/bmcs'; }
    };
  }
};

// ------------------------------------------------------------------ hyperviseurs
P.hyperviseurs = async () => {
  const e = await api('GET', '/api/etat');
  $('#page').innerHTML = `<h1>${t('hyperviseurs')}</h1>
    ${e.hyperviseurs.map(h => `<div class="carte"><h2>${esc(h.id)} — vCenter ${esc(h.adresse)}</h2><table class="cv">
      <tr><th>${t('utilisateur')}</th><td>${esc(h.utilisateur)}</td></tr><tr><th>${t('datastore')}</th><td>${esc(h.datastore)}</td></tr>
      <tr><th>${t('prefixe')}</th><td>${esc(h.perimetre.name_prefix)}</td></tr><tr><th>${t('hotes')}</th><td>${esc(h.perimetre.hosts.join(', '))}</td></tr>
      <tr><th>${t('centres')}</th><td>${esc(h.perimetre.datacenters.join(', '))}</td></tr></table>
      <div class="actions"><button class="danger" data-suppr="${esc(h.id)}">${t('supprimer')}</button></div></div>`).join('')}
    <div class="carte"><h2>vCenter</h2><div class="ligne-champs">
      <div><label>${t('identifiant')}</label><input id="hid" value="vc${e.hyperviseurs.length + 1}"></div>
      <div><label>${t('adresse')}</label><input id="had"></div><div><label>${t('port')}</label><input id="hpo" value="443" type="number"></div></div>
      <div class="ligne-champs"><div><label>${t('empreinte')}</label><input id="hem" size="70"></div><button class="second" id="b-em">${t('lire_empreinte')}</button></div>
      <div class="ligne-champs"><div><label>${t('utilisateur')}</label><input id="hus" autocomplete="off"></div>
      <div><label>${t('mdp')}</label><input id="hmd" type="password" autocomplete="new-password"></div></div>
      <div class="ligne-champs"><div><label>${t('prefixe')}</label><input id="hpr"></div><div><label>${t('hotes')}</label><input id="hho"></div>
      <div><label>${t('centres')}</label><input id="hce"></div><div><label>${t('datastore')}</label><input id="hds"></div></div>
      <div class="actions"><button id="b-ok">${t('enregistrer')}</button></div><div id="h-res"></div></div>`;
  $$('[data-suppr]').forEach(b => b.onclick = async () => { if (confirm(t('confirmer_suppr')) && await essai(() => api('DELETE', `/api/hyperviseurs/${b.dataset.suppr}`), t('fait'))) P.hyperviseurs(); });
  $('#b-em').onclick = async () => { const r = await essai(() => api('POST', '/api/hyperviseurs/empreinte', { adresse: lu('had'), port: Number(lu('hpo')) })); if (r) $('#hem').value = r.empreinte; };
  const liste = s => s.split(',').map(x => x.trim()).filter(Boolean);
  $('#b-ok').onclick = async () => {
    const r = await essai(() => api('POST', '/api/hyperviseurs', { id: lu('hid'), adresse: lu('had'), port: Number(lu('hpo')), empreinte: lu('hem'),
      utilisateur: lu('hus'), mot_de_passe: $('#hmd').value, prefixe: lu('hpr'), hotes: liste(lu('hho')), centres: liste(lu('hce')), datastore: lu('hds') }), t('fait'));
    if (r) $('#h-res').innerHTML = `<div class="message ok">${esc(r.apropos?.fullName || '')} — ${t('privileges')} : ${esc(r.privileges_manquants.join(', ') || t('aucun_manque'))}</div>`;
  };
};

// ------------------------------------------------------------------ médias, journaux, audit
P.medias = async () => {
  const r = await api('GET', '/api/medias');
  $('#page').innerHTML = `<h1>${t('medias')}</h1><div class="carte"><p>${t('occupation')} : ${octets(r.occupation.utilise)} — ${octets(r.occupation.libre)} (${r.medias.length} images)</p>
    <table><tr><th>SHA-256</th><th>${t('source')}</th><th>${t('taille')}</th><th>${t('datastores')}</th><th>${t('utilise')}</th><th></th></tr>
    ${r.medias.map(m => `<tr><td class="mono">${esc(m.sha256.slice(0, 16))}…</td><td class="mono">${esc(m.source)}</td><td>${octets(m.taille)}</td><td>${esc(m.datastores.join(', '))}</td><td>${date(m.utilise)}</td>
      <td>${moi.role === 'admin' ? `<button class="second" data-p="${esc(m.sha256)}">${t('purger')}</button>` : ''}</td></tr>`).join('')}</table></div>`;
  $$('[data-p]').forEach(b => b.onclick = async () => { if (await essai(() => api('DELETE', `/api/medias/${b.dataset.p}`), t('fait'))) P.medias(); });
};
P.requetes = async () => {
  const ni = sessionStorage.getItem('kbmc-ni') === '1';
  const [l, s] = await Promise.all([api('GET', `/api/requetes?non_implementees=${ni ? 1 : 0}&limite=400`), api('GET', '/api/requetes/synthese')]);
  $('#page').innerHTML = `<h1>${t('requetes')}</h1>
    <div class="carte"><h2>${t('synthese')}</h2><table><tr><th>BMC</th><th>${t('proto')}</th><th>${t('requete')}</th><th>${t('outil')}</th><th>n</th><th>${t('date')}</th></tr>
      ${s.map(x => `<tr><td>${esc(x.bmc)}</td><td>${esc(x.proto)}</td><td class="mono">${esc(x.methode)} ${esc(x.chemin)}</td><td>${esc(x.outil)}</td><td>${x.n}</td><td>${date(x.dernier)}</td></tr>`).join('') || `<tr><td colspan="6">${t('aucun')}</td></tr>`}</table></div>
    <div class="carte"><label><input type="checkbox" id="ni" ${ni ? 'checked' : ''} class="mw0"> ${t('non_impl')}</label>
    <table><tr><th>${t('date')}</th><th>BMC</th><th>${t('proto')}</th><th>${t('client')}</th><th>${t('requete')}</th><th>${t('statut')}</th><th>ms</th><th>${t('outil')}</th></tr>
    ${l.map(x => `<tr><td>${date(x.ts)}</td><td>${esc(x.bmc)}</td><td>${esc(x.proto)}</td><td>${esc(x.client)}</td><td class="mono">${x.implemente ? '' : '<span class="etat-warn">✗ </span>'}${esc(x.methode)} ${esc(x.chemin)}</td><td>${x.statut}</td><td>${x.ms}</td><td>${esc(x.outil)}</td></tr>`).join('')}</table></div>`;
  $('#ni').onchange = () => { sessionStorage.setItem('kbmc-ni', $('#ni').checked ? '1' : '0'); P.requetes(); };
};
P.audit = async () => {
  const l = await api('GET', '/api/audit');
  $('#page').innerHTML = `<h1>${t('audit')}</h1><div class="carte"><table><tr><th>${t('date')}</th><th>${t('acteur')}</th><th>${t('action')}</th><th>${t('cible')}</th><th>${t('detail')}</th></tr>
    ${l.map(x => `<tr><td>${date(x.ts)}</td><td>${esc(x.acteur)}</td><td>${esc(x.action)}</td><td>${esc(x.cible)}</td><td class="mono">${esc(x.detail)}</td></tr>`).join('')}</table></div>`;
};

// ------------------------------------------------------------------ fichier de configuration
P.config = async () => {
  $('#page').innerHTML = `<h1>${t('config')}</h1>
    <div class="carte"><h2>${t('exporter')}</h2><label>${t('phrase')}</label><input id="ph" type="password" autocomplete="new-password" size="40">
      <div class="actions"><button id="b-ex">${t('exporter')}</button><a class="bouton second" href="/api/config/schema" target="_blank">${t('schema_json')}</a></div></div>
    <div class="carte"><h2>${t('importer_cfg')}</h2><label>${t('fichier')}</label><input type="file" id="fi" accept=".yaml,.yml,.json">
      <textarea class="config" id="tx"></textarea><label>${t('phrase')}</label><input id="ph2" type="password" autocomplete="off" size="40">
      <div class="actions"><button class="second" id="b-ap">${t('apercu')}</button><button id="b-app" disabled>${t('appliquer')}</button></div><div id="diff"></div></div>`;
  $('#b-ex').onclick = async () => {
    const r = await essai(() => api('POST', '/api/config/export', { phrase: $('#ph').value }, true));
    if (!r) return;
    const a = document.createElement('a'); a.href = URL.createObjectURL(await r.blob());
    a.download = (r.headers.get('content-disposition') || '').match(/filename="([^"]+)"/)?.[1] || 'kbmc-config.yaml'; a.click();
  };
  $('#fi').onchange = async () => { const f = $('#fi').files[0]; if (f) $('#tx').value = await f.text(); };
  $('#b-ap').onclick = async () => {
    const r = await essai(() => api('POST', '/api/config/apercu', { texte: $('#tx').value, phrase: $('#ph2').value }));
    if (!r) return;
    $('#diff').innerHTML = (r.secrets_manquants.length ? `<div class="message erreur">${t('secrets_manquants')} : ${esc(r.secrets_manquants.join(', '))}</div>` : '') +
      (r.differences.length ? `<p>${t('sections')} : ${esc(r.sections.join(', '))}</p><table><tr><th>${t('chemin')}</th><th>${t('avant')}</th><th>${t('apres')}</th></tr>
      ${r.differences.map(d => `<tr><td class="mono">${esc(d.path)}</td><td class="mono diff-av">${esc(JSON.stringify(d.before))}</td><td class="mono diff-ap">${esc(JSON.stringify(d.after))}</td></tr>`).join('')}</table>` : `<p>${t('aucune_diff')}</p>`);
    $('#b-app').disabled = !r.differences.length;
  };
  $('#b-app').onclick = async () => { if (await essai(() => api('POST', '/api/config/appliquer', { texte: $('#tx').value, phrase: $('#ph2').value }), t('fait'))) $('#b-app').disabled = true; };
};

// ------------------------------------------------------------------ comptes
P.comptes = async () => {
  moi = await api('GET', '/api/moi');
  const l = moi.role === 'admin' ? await api('GET', '/api/comptes') : [];
  $('#page').innerHTML = `<h1>${t('comptes')}</h1><div class="grille">
    <div class="carte"><h2>${t('mon_compte')} — ${esc(moi.utilisateur)}</h2>
      <label>${t('actuel')}</label><input id="a0" type="password" autocomplete="current-password">
      <label>${t('nouveau_mdp')}</label><input id="a1" type="password" autocomplete="new-password">
      <div class="actions"><button id="b-mdp">${t('changer_mdp')}</button></div>
      <h2 class="mt18">TOTP</h2>${moi.totp ? `<p class="etat-ok">${t('totp_actif')}</p><label>${t('totp')}</label><input id="tr"><div class="actions"><button class="second" id="b-tr">${t('retirer_totp')}</button></div>`
        : `<div class="actions"><button id="b-td">${t('activer_totp')}</button></div><div id="enrol"></div>`}</div>
    ${moi.role === 'admin' ? `<div class="carte"><h2>${t('autres_comptes')}</h2><table><tr><th>${t('utilisateur')}</th><th>${t('role')}</th><th>TOTP</th><th></th></tr>
      ${l.map(c => `<tr><td>${esc(c.utilisateur)}</td><td>${esc(c.role)}</td><td>${c.totp ? '✓' : '—'}</td><td>${c.principal ? '' : `<button class="second" data-s="${esc(c.utilisateur)}">${t('supprimer')}</button>`}</td></tr>`).join('')}</table>
      <div class="ligne-champs"><div><label>${t('utilisateur')}</label><input id="nu"></div><div><label>${t('role')}</label><select id="nr"><option>viewer</option><option>admin</option></select></div>
      <div><label>${t('mdp')}</label><input id="nm" type="password" autocomplete="new-password"></div><button id="b-nu">${t('ajouter')}</button></div></div>` : ''}</div>`;
  $('#b-mdp').onclick = () => essai(() => api('POST', '/api/moi/mot-de-passe', { actuel: $('#a0').value, nouveau: $('#a1').value }), t('fait'));
  if (moi.totp) $('#b-tr').onclick = async () => { if (await essai(() => api('POST', '/api/moi/totp/retirer', { code: lu('tr') }), t('fait'))) P.comptes(); };
  else $('#b-td').onclick = async () => {
    const r = await essai(() => api('POST', '/api/moi/totp/debut'));
    if (!r) return;
    $('#enrol').innerHTML = `<p>${t('scanner')}</p><div class="qr">${r.qr_svg}</div><p class="mono">${esc(r.secret)}</p><label>${t('totp')}</label><input id="tc"><div class="actions"><button id="b-tc">${t('valider')}</button></div>`;
    $('#b-tc').onclick = async () => { if (await essai(() => api('POST', '/api/moi/totp/confirmer', { code: lu('tc') }), t('fait'))) P.comptes(); };
  };
  $$('[data-s]').forEach(b => b.onclick = async () => { if (confirm(t('confirmer_suppr')) && await essai(() => api('DELETE', `/api/comptes/${b.dataset.s}`), t('fait'))) P.comptes(); });
  if ($('#b-nu')) $('#b-nu').onclick = async () => { if (await essai(() => api('POST', '/api/comptes', { utilisateur: lu('nu'), role: lu('nr'), mot_de_passe: $('#nm').value }), t('fait'))) P.comptes(); };
};

P.schema = async () => {
  const s = Date.now();
  $('#page').innerHTML = `<h1>${t('schema')}</h1><p>${t('schema_intro')}</p><div class="actions"><button class="second" id="b-r">${t('rafraichir')}</button></div>
    ${['architecture', 'liaisons', 'flux'].map(n => `<div class="schema"><img alt="${n}" src="/api/schemas/${n}.svg?langue=${langue}&amp;theme=${themeEffectif()}&amp;t=${s}"></div>`).join('')}`;
  $('#b-r').onclick = P.schema;
};

P.ports = async () => {
  const d = await api('GET', `/api/ports?langue=${langue}`), s = Date.now();
  const tab = (cols, lignes) => `<div class="defile"><table class="ports"><thead><tr>${cols.map(c => `<th>${esc(c)}</th>`).join('')}</tr></thead>
    <tbody>${lignes.map(l => `<tr>${l.map(c => `<td>${esc(c)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
  $('#page').innerHTML = `<h1>${t('ports')}</h1><p>${t('ports_intro')}</p>
    <div class="carte"><h2>${t('ports_ouverts')}</h2><span class="badge ok">TCP ${d.ecoutes.tcp.join(', ')}</span> <span class="badge ok">UDP ${d.ecoutes.udp.join(', ')}</span></div>
    <div class="carte" id="releve"><h2>${t('ports_releve')} <button class="second" id="b-releve">${t('rafraichir_releve')}</button></h2><p>${t('ports_releve_p')}</p><div id="releve-corps"></div></div>
    <h2 class="mt20">${t('ports_modes')}</h2>
    ${d.modes.map(m => `<div class="schema"><img alt="${esc(m.titre)}" src="${esc(m.svg)}&amp;theme=${themeEffectif()}&amp;t=${s}"></div>`).join('')}
    <h2 class="mt20">${t('ports_flux')}</h2>
    ${tab(d.colonnes.map(c => c.nom), d.flux.map(f => d.colonnes.map(c => f[c.id])))}
    <h3>${esc(d.dev_titre)}</h3>${tab([t('port'), t('proto'), t('service')], d.dev.map(x => [x.port, x.proto, x.svc]))}
    <h2 class="mt20">${t('ports_annexe')}</h2><p>${t('ports_annexe_p')}</p>
    <h3>${t('nftables')} <button class="second" id="b-copier">${t('copier')}</button></h3><pre class="code" id="nft"></pre>
    <h3>${t('generique')}</h3>${tab(d.generique.colonnes, d.generique.lignes)}`;
  $('#nft').textContent = d.nftables;
  const releve = async () => {
    const r = await api('GET', '/api/ports/releve');
    const ecart = (l, cls, k) => l.length ? `<span class="badge ${cls}">${t(k)} : ${l.map(x => `${x.proto} ${x.port}`).join(', ')}</span>` : '';
    const ok = !r.manquants.length && !r.inattendus.length;
    $('#releve-corps').innerHTML = `<p><code>${esc(r.commande)}</code> — ${esc(new Date(r.date * 1000).toLocaleString(langue))}</p>
      <p>${ok ? `<span class="badge ok">${t('releve_conforme')}</span>` : ecart(r.manquants, 'ko', 'releve_manquants') + ' ' + ecart(r.inattendus, 'warn', 'releve_inattendus')}</p>
      ${tab([t('proto'), t('adresse_locale'), t('port'), t('processus')], r.lignes.map(x => [x.proto, x.adresse, x.port, x.processus || '—']))}`;
  };
  $('#b-releve').onclick = () => releve().catch(e => message(e.message, 'erreur'));
  releve().catch(e => message(e.message, 'erreur'));
  $('#b-copier').onclick = () => navigator.clipboard.writeText(d.nftables).then(() => message(t('copie'), 'ok'), e => message(e.message, 'erreur'));
};

// À propos : accessible sans session (lien du bandeau des BMC simulées).
P['a-propos'] = async () => {
  const a = await (await fetch('/api/apropos')).json();
  const ova = a.ova && a.ova.version ? `${esc(a.ova.version)}${a.ova.date ? ` — ${esc(t('ap_construite', a.ova.date))}` : ''}` : '—';
  $('#page').innerHTML = `<h1>${t('a_propos')}</h1><div class="carte apropos">
    <div class="ap-tete"><span class="ap-nom">${esc(a.nom)}</span><span class="ap-version">${esc(a.version)}</span></div>
    <p>${t('ap_desc')}</p>
    <dl class="ap-infos">
      <dt>${t('ap_version')}</dt><dd>${esc(a.version)}</dd>
      <dt>${t('ap_ova')}</dt><dd>${ova}</dd>
      <dt>${t('ap_auteurs')}</dt><dd>${esc(a.auteurs[langue])}
        <blockquote class="ap-slogan"><q>${t('ap_slogan')}</q><span>${t('ap_slogan_detail')}</span></blockquote></dd>
      <dt>${t('ap_licence')}</dt><dd>${esc(a.licence)} — <a href="${esc(a.licence_url)}" target="_blank" rel="noopener">${t('ap_licence_lien')}</a></dd>
      <dt>${t('ap_source')}</dt><dd><a href="${esc(a.source_url)}">${t('ap_source_lien')}</a><div class="ap-aide">${t('ap_source_aide')}</div></dd>
    </dl><p class="ap-aide">${t('ap_non_affil')}</p></div>`;
};
function pageAProposPublique() {
  $('#app').innerHTML = `<header class="entete"><div class="produit">kbmc <small>${esc(PUB.nom || '')} · ${esc(PUB.version || '')}</small></div>
    <div class="droite">${selecteurs()}<a class="bouton" href="#/tableau">${t('connexion')}</a></div></header>
    <main class="seul"><div id="messages"></div><div id="page"></div></main>`;
  brancherSelecteurs(changementPrefs);
  return P['a-propos']();
}

// ------------------------------------------------------------------ routeur
async function rendre() {
  document.documentElement.lang = langue;
  $('#pied').textContent = t('pied');
  const [r, arg] = (location.hash.replace(/^#\//, '') || 'tableau').split('/');
  if (!moi) return r === 'a-propos' ? pageAProposPublique() : pageConnexion();
  const f = P[r] || P.tableau;
  squelette(P[r] ? r : 'tableau');
  try { await f(arg); } catch (e) { if (moi) $('#page').innerHTML = `<div class="message erreur">${esc(e.message)}</div>`; }
}
(async () => {
  PUB = await (await fetch('/api/public')).json();
  document.title = `kbmc — ${PUB.nom}`;
  try { const r = await fetch('/api/moi'); if (r.ok) { moi = await r.json(); csrf = moi.csrf; } } catch (e) { moi = null; }
  window.addEventListener('hashchange', rendre);
  rendre();
})();
