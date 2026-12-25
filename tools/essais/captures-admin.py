#!/usr/bin/env python3
"""Captures de l'interface d'administration de l'appliance (navigateur sans affichage, Playwright).

  KBMC_ADMIN_MDP=... python3 tools/essais/captures-admin.py URL [fr|en] [clair|sombre] [page ...]
Pages : tableau bmcs nouvelle hyperviseurs medias requetes audit config comptes schema ports a-propos (toutes par
défaut) ; « a-propos-public » capture la page À propos sans session (lien du bandeau des BMC).
« config » exporte la configuration, la modifie (fuseau horaire, licence d'une BMC) et capture l'aperçu des différences sans
l'appliquer. Captures dans ~/captures/kbmc/ (variable KBMC_CAPTURES pour un autre dossier).
"""
import glob
import os
import sys

from playwright.sync_api import sync_playwright

URL = sys.argv[1]
LANGUE = sys.argv[2] if len(sys.argv) > 2 else 'fr'
THEME = sys.argv[3] if len(sys.argv) > 3 else 'sombre'
PAGES = sys.argv[4:] or ['tableau', 'bmcs', 'nouvelle', 'hyperviseurs', 'medias', 'requetes', 'audit', 'config',
                         'comptes', 'schema', 'ports', 'a-propos', 'a-propos-public']
CAP = os.path.expanduser(os.environ.get('KBMC_CAPTURES', '~/captures/kbmc'))
os.makedirs(CAP, exist_ok=True)
EXE = (glob.glob(os.path.expanduser('~/.cache/ms-playwright/chromium_headless_shell-*/*/chrome-headless-shell')) or [None])[0]

with sync_playwright() as p:
    b = p.chromium.launch(executable_path=EXE, args=['--no-sandbox'])
    ctx = b.new_context(ignore_https_errors=True, viewport={'width': 1440, 'height': 900},
                        locale='fr-FR' if LANGUE == 'fr' else 'en-US',
                        color_scheme='dark' if THEME == 'sombre' else 'light')
    page = ctx.new_page()
    page.on('dialog', lambda d: d.accept())
    page.goto(URL + '/')
    page.evaluate(f"localStorage.setItem('kbmc-langue', '{LANGUE}')")
    if 'a-propos-public' in PAGES:
        page.goto(URL + '/#/a-propos')
        page.wait_for_selector('.apropos')
        f = os.path.join(CAP, f'admin-a-propos-public-{LANGUE}-{THEME}.png')
        page.screenshot(path=f, full_page=True)
        print('capture', f)
    page.goto(URL + '/')
    page.fill('#u', os.environ.get('KBMC_ADMIN_USER', 'admin'))
    page.fill('#p', os.environ['KBMC_ADMIN_MDP'])
    page.click('#f button')
    page.wait_for_selector('#page h1')
    for nom in PAGES:
        if nom == 'a-propos-public':
            continue
        page.goto(f'{URL}/#/{nom}')
        page.wait_for_timeout(2500)
        if nom == 'nouvelle' and page.locator('#b-s').count():
            page.click('#b-s')                       # étape 2 : VM de l'inventaire
            page.wait_for_timeout(3000)
        if nom == 'config' and page.locator('#b-ex').count():
            with page.expect_download() as dl:
                page.click('#b-ex')
            texte = open(dl.value.path(), encoding='utf-8').read()
            texte = texte.replace('timezone: Europe/Paris', 'timezone: UTC', 1).replace(
                'license: enterprise', 'license: datacenter', 1)
            page.fill('#tx', texte)
            page.click('#b-ap')
            page.wait_for_timeout(2000)
        f = os.path.join(CAP, f'admin-{nom}-{LANGUE}-{THEME}.png')
        page.screenshot(path=f, full_page=nom != 'requetes')   # journal : premier écran seulement
        print('capture', f)
    b.close()
