// kbmc — préférences d'affichage appliquées avant le premier rendu (script classique chargé dans <head>, sans flash).
// Thème : « auto » (suit prefers-color-scheme, en direct, par les règles CSS), « clair » ou « sombre », mémorisé.
// Langue : choix mémorisé, sinon langue du navigateur (fr si elle commence par « fr », anglais sinon).
(function () {
  var d = document.documentElement, t = 'auto', l = '';
  try { t = localStorage.getItem('kbmc-theme') || 'auto'; l = localStorage.getItem('kbmc-langue') || ''; } catch (e) { /* stockage refusé */ }
  if (t !== 'clair' && t !== 'sombre') t = 'auto';
  if (l !== 'fr' && l !== 'en') l = (navigator.language || 'en').toLowerCase().indexOf('fr') === 0 ? 'fr' : 'en';
  d.setAttribute('data-theme', t);
  d.setAttribute('lang', l);
})();
