// kbmc — sélecteurs de thème (Auto / Clair / Sombre) et de langue (FR / EN), communs à toutes les interfaces.
const TXT = {
  fr: { theme: 'Thème', auto: 'Auto', clair: 'Clair', sombre: 'Sombre', langue: 'Langue' },
  en: { theme: 'Theme', auto: 'Auto', clair: 'Light', sombre: 'Dark', langue: 'Language' },
};
export const langue = () => (document.documentElement.getAttribute('lang') === 'fr' ? 'fr' : 'en');
export const theme = () => document.documentElement.getAttribute('data-theme') || 'auto';

/** Thème effectivement affiché (« clair » ou « sombre »), utile aux images générées côté serveur. */
export function themeEffectif() {
  const t = theme();
  if (t !== 'auto') return t;
  return matchMedia('(prefers-color-scheme: dark)').matches ? 'sombre' : 'clair';
}

function memoriser(cle, v) { try { localStorage.setItem(cle, v); } catch (e) { /* stockage refusé */ } }

/** HTML des deux sélecteurs (à insérer dans une barre d'en-tête ou une page de connexion). */
export function selecteurs() {
  const x = TXT[langue()], t = theme(), l = langue();
  return `<span class="prefs" data-brut><label class="cache" for="pref-theme">${x.theme}</label>
    <select id="pref-theme" title="${x.theme}">${['auto', 'clair', 'sombre'].map(v => `<option value="${v}" ${v === t ? 'selected' : ''}>${x[v]}</option>`).join('')}</select>
    <label class="cache" for="pref-langue">${x.langue}</label>
    <select id="pref-langue" title="${x.langue}"><option value="fr" ${l === 'fr' ? 'selected' : ''}>FR</option><option value="en" ${l === 'en' ? 'selected' : ''}>EN</option></select></span>`;
}

/** Branche les sélecteurs ; `apres(type)` est appelé après un changement (« theme » ou « langue »). */
export function brancherSelecteurs(apres) {
  const st = document.getElementById('pref-theme'), sl = document.getElementById('pref-langue');
  if (st) st.onchange = () => { document.documentElement.setAttribute('data-theme', st.value); memoriser('kbmc-theme', st.value); apres && apres('theme'); };
  if (sl) sl.onchange = () => { document.documentElement.setAttribute('lang', sl.value); memoriser('kbmc-langue', sl.value); apres && apres('langue'); };
}

/** Rappel quand le thème du système change (mode Auto) : utile aux images à régénérer. */
export function suivreSysteme(f) {
  matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => { if (theme() === 'auto') f(); });
}
