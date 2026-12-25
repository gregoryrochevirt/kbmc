#!/usr/bin/env python3
"""Parcours réel dans l'interface web d'une BMC simulée (navigateur sans affichage, Playwright) avec captures.

  python3 tools/essais/parcours-web.py URL UTILISATEUR MOT_DE_PASSE ÉTAPE [ARGUMENT]
Langue du navigateur : KBMC_LANGUE=fr|en (anglais par défaut) ; thème du système : KBMC_THEME=dark|light.
ÉTAPE : tableau | media <url-iso> | demarrage-cd | allumer | eteindre | console <fichier.png> | page <route> <fichier.png>
        | clavier <fichier.png> <touche|texte:…|pause:N> …   (frappes dans la console virtuelle)
Captures dans ~/captures/kbmc/ (variable KBMC_CAPTURES pour un autre dossier).
"""
import glob
import os
import sys
import time

from playwright.sync_api import sync_playwright

URL, U, MDP, ETAPE = sys.argv[1:5]
ARGS = sys.argv[5:]
CAP = os.path.expanduser(os.environ.get('KBMC_CAPTURES', '~/captures/kbmc'))
os.makedirs(CAP, exist_ok=True)
EXE = (glob.glob(os.path.expanduser('~/.cache/ms-playwright/chromium_headless_shell-*/*/chrome-headless-shell')) or [None])[0]


def cap(page, nom):
    f = os.path.join(CAP, nom)
    page.screenshot(path=f, full_page=True)
    print('capture', f)


with sync_playwright() as p:
    b = p.chromium.launch(executable_path=EXE, args=['--no-sandbox'])
    # langue du navigateur (KBMC_LANGUE fr | en, anglais par défaut) et thème du système (KBMC_THEME dark | light)
    ctx = b.new_context(ignore_https_errors=True, viewport={'width': 1440, 'height': 900},
                        locale='fr-FR' if os.environ.get('KBMC_LANGUE') == 'fr' else 'en-US',
                        color_scheme=os.environ.get('KBMC_THEME', 'dark'))
    page = ctx.new_page()
    page.on('dialog', lambda d: d.accept())
    page.goto(URL + '/')
    page.fill('#u', U)
    page.fill('#p', MDP)
    page.click('button[type=submit]')
    page.wait_for_selector('nav.menu')
    if ETAPE == 'tableau':
        page.wait_for_timeout(4000)
        cap(page, ARGS[0] if ARGS else 'bmc-tableau.png')
    elif ETAPE == 'media':
        page.goto(URL + '/#/configuration/virtual-media')
        page.wait_for_selector('#img0')
        page.fill('#img0', ARGS[0])
        page.click('[data-cx="0"]')
        page.wait_for_timeout(2500)
        cap(page, 'bmc-media-connexion.png')
        t0 = time.time()
        while time.time() - t0 < 1800:
            page.goto(URL + '/#/configuration/virtual-media')
            page.wait_for_timeout(3000)
            txt = page.inner_text('#page').split('Remote File Share 2')[0].split('Partage de fichiers distant 2')[0]
            en_cours = 'Connecting' in txt or 'Connexion en cours' in txt
            if ('Connected' in txt or 'Connecté' in txt) and not en_cours:
                break
            if ('Not connected' in txt or 'Non connecté' in txt) and t0 + 20 < time.time():
                print(txt[:800])
                break
            time.sleep(10)
        cap(page, 'bmc-media-connecte.png')
    elif ETAPE == 'demarrage-cd':
        page.goto(URL + '/#/configuration/bios')
        page.wait_for_selector('#obd')
        page.select_option('#obd', 'Cd')
        page.select_option('#obo', 'Once')
        page.click('#b-obd')
        page.wait_for_timeout(2500)
        cap(page, 'bmc-bios-demarrage-unique.png')
    elif ETAPE in ('allumer', 'eteindre'):
        page.goto(URL + '/#/dashboard')
        page.wait_for_selector('#alim')
        page.click('#alim > button')
        page.click('[data-reset="%s"]' % ('On' if ETAPE == 'allumer' else 'ForceOff'))
        page.wait_for_timeout(5000)
        cap(page, f'bmc-{ETAPE}.png')
    elif ETAPE == 'console':
        page.goto(URL + '/#/dashboard')
        with page.expect_popup() as pop:
            page.click('#b-console')
        c = pop.value
        c.set_viewport_size({'width': 1100, 'height': 860})
        c.wait_for_timeout(int(ARGS[1]) * 1000 if len(ARGS) > 1 else 8000)
        f = os.path.join(CAP, ARGS[0] if ARGS else 'bmc-console.png')
        c.screenshot(path=f)
        print('capture', f, c.inner_text('#etat'))
    elif ETAPE == 'clavier':
        # frappes dans la console virtuelle (installateur interactif) : noms de touches Playwright (Enter, F11, Tab…),
        # « texte:… » pour taper du texte, « pause:N » pour attendre N secondes ; capture finale
        page.goto(URL + '/#/dashboard')
        with page.expect_popup() as pop:
            page.click('#b-console')
        c = pop.value
        c.set_viewport_size({'width': 1100, 'height': 860})
        c.wait_for_selector('#ecran canvas')
        c.wait_for_timeout(3000)
        c.click('#ecran canvas')
        for k in ARGS[1:]:
            if k.startswith('pause:'):
                c.wait_for_timeout(int(k[6:]) * 1000)
            elif k.startswith('texte:'):
                c.keyboard.type(k[6:], delay=150)
            else:
                c.keyboard.press(k)
                c.wait_for_timeout(1500)
        f = os.path.join(CAP, ARGS[0])
        c.screenshot(path=f)
        print('capture', f, c.inner_text('#etat'))
    elif ETAPE == 'page':
        page.goto(URL + '/#/' + ARGS[0])
        page.wait_for_timeout(3500)
        cap(page, ARGS[1])
    # fermeture de la session Redfish (le nombre de sessions simultanées est limité, comme sur le matériel)
    page.bring_to_front()
    if page.locator('#b-deco').count():
        page.click('#b-deco')
        page.wait_for_timeout(500)
    b.close()
