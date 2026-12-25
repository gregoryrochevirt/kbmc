#!/usr/bin/env python3
"""Installation d'un OS par l'interface web reproduite d'une BMC simulée iLO, XCC ou IMM2 (navigateur sans affichage,
Playwright), avec captures. Pour l'iDRAC : parcours-web.py.

  python3 tools/essais/parcours-famille.py FAMILLE URL UTILISATEUR MOT_DE_PASSE ÉTAPE [ARGUMENT]
FAMILLE : ilo | xcc | imm2
ÉTAPE : media <url-iso>   monte l'image (page Virtual Media / Remote Console / Remote Control) et attend « connecté »
        demarrage-cd      démarrage unique sur le CD/DVD (Boot Order / Boot Options / PXE Network Boot)
        allumer | redemarrer | eteindre   (Server Power / Power Action / Server Power Actions)
        ejecter           démonte l'image
        page <route> <fichier.png>       capture d'une page de l'interface
        console <fichier.png>            capture de la console virtuelle (après 8 s)
Langue du navigateur : KBMC_LANGUE=fr|en (anglais par défaut) ; thème du système : KBMC_THEME=dark|light.
Captures dans ~/captures/kbmc/ (variable KBMC_CAPTURES pour un autre dossier).
"""
import glob
import os
import sys
import time

from playwright.sync_api import sync_playwright

FAM, URL, U, MDP, ETAPE = sys.argv[1:6]
ARGS = sys.argv[6:]
CAP = os.path.expanduser(os.environ.get('KBMC_CAPTURES', '~/captures/kbmc'))
os.makedirs(CAP, exist_ok=True)
EXE = (glob.glob(os.path.expanduser('~/.cache/ms-playwright/chromium_headless_shell-*/*/chrome-headless-shell')) or [None])[0]

# route de chaque geste, par famille
R = {
    'ilo': {'media': 'remote-console/virtual-media', 'boot': 'administration/boot-order', 'power': 'power-thermal',
            'console': 'remote-console'},
    'xcc': {'media': 'remote-console', 'boot': 'server-configuration', 'power': 'home', 'console': 'remote-console'},
    'imm2': {'media': 'server/remote-control', 'boot': 'server/boot', 'power': 'server/power',
             'console': 'server/remote-control'},
}[FAM]
# action d'alimentation reproduite : (bouton ou valeur, type Redfish)
ALIM = {
    'ilo': {'allumer': 'PushPowerButton', 'redemarrer': 'ForceRestart', 'eteindre': 'ForceOff'},
    'xcc': {'allumer': 'On', 'redemarrer': 'ForceRestart', 'eteindre': 'ForceOff'},
    'imm2': {'allumer': 'On', 'redemarrer': 'ForceRestart', 'eteindre': 'ForceOff'},
}[FAM]


def cap(page, nom):
    f = os.path.join(CAP, nom)
    page.screenshot(path=f, full_page=True)
    print('capture', f)


def aller(page, route):
    page.goto(f'{URL}/#/{route}')
    page.wait_for_timeout(2500)


def texte_media(page):
    t = page.inner_text('#page')
    return t


with sync_playwright() as p:
    b = p.chromium.launch(executable_path=EXE, args=['--no-sandbox'])
    ctx = b.new_context(ignore_https_errors=True, viewport={'width': 1440, 'height': 900},
                        locale='fr-FR' if os.environ.get('KBMC_LANGUE') == 'fr' else 'en-US',
                        color_scheme=os.environ.get('KBMC_THEME', 'dark'))
    page = ctx.new_page()
    page.on('dialog', lambda d: d.accept())
    page.goto(URL + '/')
    page.fill('#u', U)
    page.fill('#p', MDP)
    page.click('button[type=submit]')
    page.wait_for_selector('nav')
    if ETAPE == 'media':
        aller(page, R['media'])
        champ = {'ilo': '#url', 'xcc': '#uri', 'imm2': '#img'}[FAM]
        page.fill(champ, ARGS[0])
        if FAM == 'ilo':
            page.check('#bonr')
        page.click({'ilo': '#b-ins', 'xcc': '#b-mnt', 'imm2': '#b-mnt'}[FAM])
        page.wait_for_timeout(2500)
        cap(page, f'{FAM}-media-connexion.png')
        t0 = time.time()
        while time.time() - t0 < 1800:
            aller(page, R['media'])
            ej = {'ilo': '#b-ej', 'xcc': '#b-um', 'imm2': '#b-um'}[FAM]
            if page.locator(ej).is_enabled() and 'Connecting' not in texte_media(page) \
                    and 'Connexion en cours' not in texte_media(page):
                break
            time.sleep(5)
        print('média connecté en', round(time.time() - t0), 's')
        cap(page, f'{FAM}-media-connecte.png')
    elif ETAPE == 'demarrage-cd':
        aller(page, R['boot'])
        page.select_option('#otb', 'Cd')
        page.click('#b-otb')
        page.wait_for_timeout(2500)
        cap(page, f'{FAM}-demarrage-cd.png')
    elif ETAPE in ('allumer', 'redemarrer', 'eteindre'):
        aller(page, R['power'])
        typ = ALIM[ETAPE]
        if FAM == 'ilo':
            page.click(f'[data-btn="{typ}"]')
        elif FAM == 'xcc':
            page.click('#alim > button')
            page.click(f'#alim [data-reset="{typ}"]')
        else:
            page.select_option('#act', typ)
            page.click('#b-go')
        page.wait_for_timeout(3000)
        cap(page, f'{FAM}-{ETAPE}.png')
    elif ETAPE == 'ejecter':
        aller(page, R['media'])
        page.click({'ilo': '#b-ej', 'xcc': '#b-um', 'imm2': '#b-um'}[FAM])
        page.wait_for_timeout(3000)
        cap(page, f'{FAM}-media-ejecte.png')
    elif ETAPE == 'page':
        aller(page, ARGS[0])
        page.wait_for_timeout(2000)
        cap(page, ARGS[1])
    elif ETAPE == 'console':
        aller(page, R['console'])
        with ctx.expect_page() as nv:
            page.click({'ilo': '#b-c', 'xcc': '#b-c', 'imm2': '#b-c'}[FAM])
        c = nv.value
        c.wait_for_timeout(8000)
        cap(c, ARGS[0])
    else:
        sys.exit(f'étape inconnue : {ETAPE}')
    b.close()
