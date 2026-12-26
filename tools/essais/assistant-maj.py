#!/usr/bin/env python3
"""Essai réel du correctif 0.3.1 (assistant de premier démarrage après une mise à jour), navigateur sans affichage.

  assistant-maj.py URL UTILISATEUR MDP NOM attendu=assistant|tableau

Connexion par mot de passe seul ; écran « mot de passe de l'OVF » refermé par « Plus tard » s'il est proposé (une fois
par onglet, il ne compte pas) ; relève ensuite l'écran affiché : l'étape Machine de l'assistant (#b-garder) ou le
tableau de bord (#page h1), sans cliquer « Terminé ». Capture $KBMC_CAPTURES/NOM.png (défaut ~/captures/kbmc/fix),
version servie et champ `assistant` de /api/v1/me affichés. Code retour 1 si l'écran n'est pas celui attendu.
"""
import glob
import os
import sys

from playwright.sync_api import sync_playwright

URL, UTIL, MDP, NOM, ATTENDU = sys.argv[1].rstrip('/'), sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5].split('=')[1]
CAP = os.path.expanduser(os.environ.get('KBMC_CAPTURES', '~/captures/kbmc/fix'))
os.makedirs(CAP, exist_ok=True)
EXE = (glob.glob(os.path.expanduser('~/.cache/ms-playwright/chromium_headless_shell-*/*/chrome-headless-shell'))
       or [None])[0]

with sync_playwright() as p:
    b = p.chromium.launch(executable_path=EXE, args=['--no-sandbox'])
    ctx = b.new_context(ignore_https_errors=True, viewport={'width': 1280, 'height': 900}, locale='fr-FR')
    page = ctx.new_page()
    page.goto(URL + '/')
    page.wait_for_selector('#f')
    page.fill('#u', UTIL)
    page.fill('#p', MDP)
    page.click('#f button')
    page.wait_for_selector('#b-tard, #b-garder, #page h1', timeout=20000)
    if page.locator('#b-tard').count():
        page.click('#b-tard')
        page.wait_for_selector('#b-garder, #page h1', timeout=20000)
    vu = 'assistant' if page.locator('#b-garder').count() else 'tableau'
    pub = page.evaluate("fetch('/api/public').then(r => r.json())")
    moi = page.evaluate("fetch('/api/v1/me').then(r => r.json())")
    f = os.path.join(CAP, NOM + '.png')
    page.screenshot(path=f, full_page=True)
    print(f"version {pub['version']} : écran {vu}, /api/v1/me assistant={moi['assistant']}, capture {f}")
    b.close()
sys.exit(0 if vu == ATTENDU else 1)
