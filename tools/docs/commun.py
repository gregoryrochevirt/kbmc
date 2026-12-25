"""Page HTML autonome commune aux documents générés (docs/kbmc-schemas.html, docs/ports.html) : aucune ressource
externe, français / anglais selon le navigateur, thème Auto / Clair / Sombre, choix mémorisés et appliqués avant
l'affichage."""
from html import escape

from kbmc import schemas

# libellés des sélecteurs, dans chaque langue
SEL = {'fr': ('Thème', 'Auto', 'Clair', 'Sombre', 'Langue'), 'en': ('Theme', 'Auto', 'Light', 'Dark', 'Language')}


def page(titre: str, blocs: list[str], css: str = '') -> str:
    """blocs : sections déjà rendues, une par langue (<section class="l-fr">…, <section class="l-en">…)."""
    selecteurs = ''.join(
        f'<span class="l-{lg}"><label>{SEL[lg][0]} <select class="p-theme"><option value="auto">{SEL[lg][1]}</option>'
        f'<option value="clair">{SEL[lg][2]}</option><option value="sombre">{SEL[lg][3]}</option></select></label> '
        f'<label>{SEL[lg][4]} <select class="p-langue"><option value="fr">Français</option>'
        f'<option value="en">English</option></select></label></span>' for lg in ('fr', 'en'))
    CL, SO = schemas.THEMES['clair'], schemas.THEMES['sombre']
    return f'''<!DOCTYPE html>
<html lang="fr" data-theme="auto"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(titre)}</title>
<script>
/* Thème (auto / clair / sombre) et langue mémorisés ; langue du navigateur par défaut ; appliqués avant l'affichage. */
(function () {{
  var d = document.documentElement, t = 'auto', l = '';
  try {{ t = localStorage.getItem('kbmc-theme') || 'auto'; l = localStorage.getItem('kbmc-langue') || ''; }} catch (e) {{}}
  if (t !== 'clair' && t !== 'sombre') t = 'auto';
  if (l !== 'fr' && l !== 'en') l = (navigator.language || 'en').toLowerCase().indexOf('fr') === 0 ? 'fr' : 'en';
  d.setAttribute('data-theme', t); d.setAttribute('lang', l);
}})();
</script>
<style>
:root{{--f:#f3f5f7;--t:#1b2a33;--a:#0f6f99;color-scheme:light}}
:root[data-theme="sombre"]{{--f:#0d1a20;--t:#f2f6f8;--a:#4aaed9;color-scheme:dark}}
@media (prefers-color-scheme: dark){{:root[data-theme="auto"]{{--f:#0d1a20;--t:#f2f6f8;--a:#4aaed9;color-scheme:dark}}}}
html[data-theme="clair"] svg{{{CL}}}
html[data-theme="sombre"] svg{{{SO}}}
html[lang="fr"] .l-en, html[lang="en"] .l-fr{{display:none}}
body{{margin:0;padding:24px;background:var(--f);color:var(--t);font:15px 'Noto Sans','DejaVu Sans',sans-serif}}
nav{{display:flex;gap:18px;flex-wrap:wrap}} select{{font:inherit;font-size:14px}}
figure{{margin:22px 0;overflow-x:auto}} svg{{max-width:100%;height:auto}}
h1{{font-weight:500}} p{{max-width:900px;line-height:1.5}} .pied{{font-size:13px}}
{css}
</style></head><body>
<nav>{selecteurs}</nav>
{''.join(blocs)}
<script>
(function () {{
  var d = document.documentElement;
  function sync() {{
    document.querySelectorAll('.p-theme').forEach(function (s) {{ s.value = d.getAttribute('data-theme'); }});
    document.querySelectorAll('.p-langue').forEach(function (s) {{ s.value = d.getAttribute('lang'); }});
  }}
  function garde(k, v) {{ try {{ localStorage.setItem(k, v); }} catch (e) {{}} }}
  document.querySelectorAll('.p-theme').forEach(function (s) {{ s.onchange = function () {{ d.setAttribute('data-theme', s.value); garde('kbmc-theme', s.value); sync(); }}; }});
  document.querySelectorAll('.p-langue').forEach(function (s) {{ s.onchange = function () {{ d.setAttribute('lang', s.value); garde('kbmc-langue', s.value); sync(); }}; }});
  sync();
}})();
</script>
</body></html>
'''
