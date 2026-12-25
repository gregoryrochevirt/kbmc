#!/usr/bin/env python3
"""Génère la documentation des ports de kbmc à partir de kbmc/ports.py (source unique, aussi servie par la page
« Ports » de l'interface d'administration) :
  docs/ports.md                           tableau des flux, schémas, règles de pare-feu (français)
  docs/ports.html                         page autonome français / anglais, thème Auto / Clair / Sombre
  docs/schemas/ports-<mode>-<langue>.svg  un schéma par mode de déploiement
tests/test_ports.py vérifie que ces fichiers sont à jour.
Usage : python3 tools/docs/ports.py"""
import os
import sys
from html import escape

RACINE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, RACINE)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kbmc import ports  # noqa: E402
import commun  # noqa: E402

TEXTE = {
    'fr': {
        'titre': 'Ports et flux réseau de kbmc',
        'intro': "Tous les flux de l'appliance kbmc, relevés dans le code et contrôlés par « ss -tulpn » sur l'appliance. "
                 "Le pare-feu de l'appliance (nftables) n'ouvre que les ports d'écoute des BMC déclarées, recalculés à "
                 "chaque modification de la configuration ; tout le reste entrant est refusé.",
        'modes': 'Modes de déploiement', 'flux': 'Tableau des flux', 'annexe': 'Annexe : règles de pare-feu',
        'annexe_p': "Règles prêtes à copier pour un pare-feu placé entre la zone des outils, l'appliance et la zone des "
                    "hyperviseurs (troisième mode). Adapter les adresses ; retirer les lignes des flux facultatifs non utilisés.",
        'nft': 'nftables', 'gen': 'Table générique',
        'pied': "kbmc — AGPL-3.0-or-later. Les noms de produits cités décrivent une compatibilité ; kbmc n'est affilié à "
                "aucun éditeur.",
    },
    'en': {
        'titre': 'kbmc ports and network flows',
        'intro': 'Every flow of the kbmc appliance, taken from the code and checked with “ss -tulpn” on the appliance. '
                 'The appliance firewall (nftables) only opens the listening ports of the declared BMCs, recomputed on '
                 'every configuration change; all other inbound traffic is dropped.',
        'modes': 'Deployment modes', 'flux': 'Flow table', 'annexe': 'Appendix: firewall rules',
        'annexe_p': 'Ready-to-copy rules for a firewall placed between the tools zone, the appliance and the hypervisor '
                    'zone (third mode). Adjust the addresses; remove the lines of optional flows you do not use.',
        'nft': 'nftables', 'gen': 'Generic table',
        'pied': 'kbmc — AGPL-3.0-or-later. Product names describe compatibility only; kbmc is not affiliated with any vendor.',
    },
}
CSS = ('table.ports{border-collapse:collapse;font-size:13px;margin:12px 0}'
       'table.ports th,table.ports td{border:1px solid color-mix(in srgb,var(--t) 25%,transparent);padding:5px 8px;'
       'text-align:left;vertical-align:top}table.ports th{background:color-mix(in srgb,var(--a) 14%,transparent)}'
       'pre{overflow-x:auto;padding:12px;border:1px solid color-mix(in srgb,var(--t) 25%,transparent);font-size:12.5px}'
       '.tab{overflow-x:auto}')


def generer() -> dict[str, str]:
    """Contenu attendu de chaque fichier généré (chemin relatif à la racine du dépôt → texte)."""
    sortie = {}
    for langue in ('fr', 'en'):
        for mode, svg in ports.tous(langue).items():
            sortie[f'docs/schemas/ports-{mode}-{langue}.svg'] = svg + '\n'
    T = TEXTE['fr']
    md = [f'# {T["titre"]}', '',
          '<!-- Fichier généré par tools/docs/ports.py à partir de kbmc/ports.py : ne pas modifier à la main. -->', '',
          T['intro'], '', "La même page est servie par l'interface d'administration (menu **Ports**), en français ou en "
          "anglais, thème clair ou sombre ; la version autonome est [ports.html](ports.html).", '',
          f'## {T["modes"]}', '']
    for mode in ports.MODES:
        md += [f'### {ports.TXT["fr"]["mode_" + {"alias": "alias", "vlan": "vlan", "pare-feu": "fw"}[mode]]}', '',
               f'![{mode}](schemas/ports-{mode}-fr.svg)', '']
    md += ['Trait plein : TCP ; tirets : UDP. Chaque flèche va de l\'initiateur de la connexion vers le port d\'écoute.',
           '', f'## {T["flux"]}', '', ports.tableau_md('fr'), f'## {T["annexe"]}', '', T['annexe_p'], '',
           f'### {T["nft"]}', '', '```nft', ports.nftables('fr').rstrip(), '```', '', f'### {T["gen"]}', '',
           ports.generique_md('fr'), '', T['pied'], '']
    sortie['docs/ports.md'] = '\n'.join(md)
    blocs = []
    for langue in ('fr', 'en'):
        T, L = TEXTE[langue], ports.TXT[langue]
        figs = ''.join(f'<h3>{escape(L["mode_" + {"alias": "alias", "vlan": "vlan", "pare-feu": "fw"}[m]])}</h3>'
                       f'<figure>{ports.schema(m, langue)}</figure>' for m in ports.MODES)
        blocs.append(f'<section lang="{langue}" class="l-{langue}"><h1>{escape(T["titre"])}</h1><p>{escape(T["intro"])}</p>'
                     f'<h2>{escape(T["modes"])}</h2>{figs}<h2>{escape(T["flux"])}</h2>'
                     f'<div class="tab">{ports.tableau_html(langue)}</div><h2>{escape(T["annexe"])}</h2>'
                     f'<p>{escape(T["annexe_p"])}</p><h3>{T["nft"]}</h3><pre>{escape(ports.nftables(langue))}</pre>'
                     f'<h3>{escape(T["gen"])}</h3><div class="tab">{ports.generique_html(langue)}</div>'
                     f'<p class="pied">{escape(T["pied"])}</p></section>')
    sortie['docs/ports.html'] = commun.page('kbmc — ports', blocs, CSS)
    return sortie


if __name__ == '__main__':
    for chemin, texte in generer().items():
        os.makedirs(os.path.dirname(os.path.join(RACINE, chemin)), exist_ok=True)
        with open(os.path.join(RACINE, chemin), 'w', encoding='utf-8') as f:
            f.write(texte)
        print(chemin)
