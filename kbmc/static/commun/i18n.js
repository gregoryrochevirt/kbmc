// kbmc — traduction française de l'interface d'une BMC simulée. Les textes source sont en anglais (noms de menus,
// de pages et de champs de l'interface simulée) ; /static/fr.json (dossier de l'interface : dell, ilo, xcc, imm2)
// et /static/commun/fr.json (console, textes partagés) donnent leur traduction, rédigée pour kbmc.
// Deux mécanismes : t() pour les textes construits (avec {0}, {1}…), et traduire() qui remplace dans le DOM les
// textes et attributs (title, alt, placeholder, aria-label) dont la valeur exacte figure dans le dictionnaire.
// Les réponses Redfish, racadm et IPMI restent en anglais, comme sur le matériel.
import { langue } from '/static/commun/prefs.js';

let FR = {};
export async function charger() {
  const lire = async u => { try { return await (await fetch(u, { cache: 'no-cache' })).json(); } catch (e) { return {}; } };
  const [commun, propre] = await Promise.all([lire('/static/commun/fr.json'), lire('/static/fr.json')]);
  FR = { ...commun, ...propre };
}

export function t(s, ...args) {
  let r = langue() === 'fr' && FR[s] !== undefined ? FR[s] : s;
  args.forEach((a, i) => { r = r.split(`{${i}}`).join(String(a)); });
  return r;
}

const ATTRS = ['title', 'alt', 'placeholder', 'aria-label'];
function traduireNoeud(n) {
  if (n.nodeType === 3) {
    const brut = n.nodeValue, s = brut.trim();
    if (s && FR[s] !== undefined) n.nodeValue = brut.replace(s, FR[s]);
    return;
  }
  if (n.nodeType !== 1 || n.closest('[data-brut]')) return;
  for (const a of ATTRS) {
    const v = n.getAttribute(a);
    if (v && FR[v] !== undefined) n.setAttribute(a, FR[v]);
  }
  const w = document.createTreeWalker(n, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT);
  for (let x = w.nextNode(); x; x = w.nextNode()) {
    if (x.nodeType === 1) {
      if (x.hasAttribute('data-brut')) continue;
      for (const a of ATTRS) { const v = x.getAttribute(a); if (v && FR[v] !== undefined) x.setAttribute(a, FR[v]); }
    } else if (!x.parentElement?.closest('[data-brut]')) traduireNoeud(x);
  }
}

/** Traduit le document puis toute partie ajoutée ensuite (rendu des pages), tant que la langue est le français. */
export function observer() {
  const obs = new MutationObserver(l => {
    if (langue() !== 'fr') return;
    obs.disconnect();
    l.forEach(m => m.addedNodes.forEach(traduireNoeud));
    obs.observe(document.body, { childList: true, subtree: true });
  });
  if (langue() === 'fr') traduireNoeud(document.body);
  obs.observe(document.body, { childList: true, subtree: true });
}
