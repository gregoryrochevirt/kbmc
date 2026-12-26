#!/usr/bin/env python3
"""Génère la page Ports de kbmc à partir de tools/docs/ports_data.py (source unique) :
docs/images/ports-*-{fr,en}.svg, docs/ports.md, docs/ports.en.md, docs/ports.html, et pour l'interface
d'administration kbmc/static/admin/ports-data.js + ports.css (CSP style-src 'self' : feuille séparée, SVG sans
<style>) lus par kbmc/static/admin/ports-view.js (composant Ports commun).

Usage : python3 tools/docs/schema-ports.py
"""
import sys
from pathlib import Path

ICI = Path(__file__).resolve().parent
RACINE = ICI.parents[1]
STATIQUE = RACINE / 'kbmc' / 'static' / 'admin'
sys.path.insert(0, str(ICI))
import ports_schema  # noqa: E402
from ports_data import DONNEES  # noqa: E402


def generer():
    return ports_schema.generer(DONNEES, RACINE, ui_js=STATIQUE / 'ports-data.js', ui_css=STATIQUE / 'ports.css')


if __name__ == '__main__':
    for p in generer():
        print(p.relative_to(RACINE))
