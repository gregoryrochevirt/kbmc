#!/usr/bin/env python3
"""Génère docs/kbmc-config.schema.json depuis le modèle de validation (kbmc/configfile.py).
Usage : python3 tools/config-schema.py [--check]"""
import json
import os
import sys

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RACINE)
from kbmc import configfile  # noqa: E402

CIBLE = os.path.join(RACINE, 'docs', 'kbmc-config.schema.json')
texte = json.dumps(configfile.json_schema(), indent=2, ensure_ascii=False) + '\n'
if '--check' in sys.argv:
    actuel = open(CIBLE, encoding='utf-8').read() if os.path.exists(CIBLE) else ''
    sys.exit(0 if actuel == texte else 'docs/kbmc-config.schema.json n\'est pas à jour : python3 tools/config-schema.py')
with open(CIBLE, 'w', encoding='utf-8') as f:
    f.write(texte)
print(CIBLE)
