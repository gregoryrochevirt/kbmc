#!/usr/bin/env python3
"""Génère les schémas de kbmc à partir de l'exemple de configuration (kbmc/schemas.py) :
  docs/schemas/<schéma>-<langue>.svg   (thème du système : clair ou sombre)
  docs/kbmc-schemas.html               (page autonome, sans ressource externe : français / anglais selon le navigateur,
                                        thème Auto / Clair / Sombre, choix mémorisés)
L'interface d'administration dessine les mêmes schémas avec les valeurs réelles (Tableau de bord > Schéma).
Usage : python3 tools/docs/schemas.py"""
import os
import sys
from html import escape

RACINE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, RACINE)
from kbmc import schemas  # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import commun  # noqa: E402

d = schemas.exemple()
dossier = os.path.join(RACINE, 'docs', 'schemas')
os.makedirs(dossier, exist_ok=True)
for langue in ('fr', 'en'):
    for nom, svg in schemas.tous(d, langue).items():
        with open(os.path.join(dossier, f'{nom}-{langue}.svg'), 'w', encoding='utf-8') as f:
            f.write(svg + '\n')

INTRO = {
    'fr': ('Schémas de kbmc', 'kbmc fait passer des machines virtuelles pour des serveurs physiques : chaque VM liée reçoit '
           'une BMC simulée sur une IP dédiée (interface web, Redfish, racadm en SSH, IPMI). Les gestes faits sur la BMC '
           'agissent réellement sur la VM par l\'API de l\'hyperviseur.'),
    'en': ('kbmc diagrams', 'kbmc makes virtual machines look like physical servers: each linked VM gets a simulated BMC on a '
           'dedicated IP (web interface, Redfish, racadm over SSH, IPMI). Actions taken on the BMC really act on the VM '
           'through the hypervisor API.'),
}
PIED = {
    'fr': "kbmc — AGPL-3.0-or-later. Les noms de produits cités décrivent une compatibilité ; kbmc n'est affilié à aucun éditeur.",
    'en': 'kbmc — AGPL-3.0-or-later. Product names describe compatibility only; kbmc is not affiliated with any vendor.',
}
blocs = []
for langue in ('fr', 'en'):
    t, p = INTRO[langue]
    s = schemas.tous(d, langue)
    blocs.append(f'<section lang="{langue}" class="l-{langue}"><h1>{escape(t)}</h1><p>{escape(p)}</p>'
                 + ''.join(f'<figure>{s[n]}</figure>' for n in ('architecture', 'liaisons', 'flux'))
                 + f'<p class="pied">{escape(PIED[langue])}</p></section>')
page = commun.page('kbmc — schémas / diagrams', blocs)
with open(os.path.join(RACINE, 'docs', 'kbmc-schemas.html'), 'w', encoding='utf-8') as f:
    f.write(page)
print(os.path.join(RACINE, 'docs', 'kbmc-schemas.html'))
