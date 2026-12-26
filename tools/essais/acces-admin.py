#!/usr/bin/env python3
"""Essai de l'accès administrateur (règle commune des appliances) dans un navigateur sans affichage (Playwright),
contre une appliance déployée ou le serveur de développement. Captures en français / anglais, clair / sombre.

  acces-admin.py URL mdp-seul   UTILISATEUR MDP   connexion par mot de passe seul (OVF, TOTP décochée) ; écran
                                                  « Changer de mot de passe » proposé puis « Plus tard »
  acces-admin.py URL totp-ovf   UTILISATEUR MDP   première connexion avec TOTP demandée au déploiement : écran du QR
                                                  code, enregistrement, puis nouvelle connexion qui exige le code
  acces-admin.py URL enrolement CODE MDP [--sans-totp]
                                                  premier accès par code d'enrôlement (OVF sans mot de passe ou
                                                  après « kbmc-ctl reset-admin ») : code, compte + QR code, puis
                                                  étapes Machine, Accès centralisé, Terminé de l'assistant
  acces-admin.py URL pages      UTILISATEUR MDP   pages de l'administration commune (Accès & sécurité, Réglages,
                                                  Système, Mises à jour, Configuration, Alertes, Journaux, Journal
                                                  d'audit, Ports, À propos, Mon compte, menu utilisateur) ; code
                                                  TOTP calculé depuis $KBMC_TOTP_FICHIER si le compte en a un
Captures dans $KBMC_CAPTURES (défaut ~/captures/kbmc/acces-admin). Le secret TOTP enregistré est écrit dans
$KBMC_TOTP_FICHIER s'il est donné (fichier hors dépôt), jamais affiché.
"""
import glob
import json
import os
import sys
import urllib.request
import ssl

from playwright.sync_api import sync_playwright

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
from kbmc import crypto  # noqa: E402

URL, MODE = sys.argv[1].rstrip('/'), sys.argv[2]
ARGS = sys.argv[3:]
CAP = os.path.expanduser(os.environ.get('KBMC_CAPTURES', '~/captures/kbmc/acces-admin'))
os.makedirs(CAP, exist_ok=True)
EXE = (glob.glob(os.path.expanduser('~/.cache/ms-playwright/chromium_headless_shell-*/*/chrome-headless-shell'))
       or [None])[0]
VARIANTES = [('fr', 'clair'), ('fr', 'sombre'), ('en', 'clair'), ('en', 'sombre')]


def public():
    with urllib.request.urlopen(URL + '/api/public', context=ssl._create_unverified_context(), timeout=20) as r:
        return json.load(r)


CHOISIR = """([id, v]) => { const e = document.getElementById(id); e.value = v; e.dispatchEvent(new Event('change')); }"""


def choisir(page, ident, valeur):
    """Sélecteur de langue ou de thème (carte de connexion ou menu utilisateur, même replié)."""
    page.evaluate(CHOISIR, [ident, valeur])


def capturer(page, nom, avant=None):
    """Même écran dans les quatre variantes, par les sélecteurs (l'étape en cours est gardée) ; `avant(page)` est
    rejoué après chaque changement (menu à rouvrir…)."""
    for langue, theme in VARIANTES:
        choisir(page, 'pref-langue', langue)
        page.wait_for_timeout(300)
        choisir(page, 'pref-theme', theme)
        page.wait_for_timeout(500)
        if avant:
            avant(page)
        f = os.path.join(CAP, f'{nom}-{langue}-{theme}.png')
        page.screenshot(path=f, full_page=True)
        print('capture', f)
    choisir(page, 'pref-langue', 'fr')
    page.wait_for_timeout(300)


def ouvrir(p):
    b = p.chromium.launch(executable_path=EXE, args=['--no-sandbox'])
    ctx = b.new_context(ignore_https_errors=True, bypass_csp=True, viewport={'width': 1280, 'height': 900}, locale='fr-FR')
    page = ctx.new_page()
    page.goto(URL + '/')
    page.wait_for_selector('#f')
    return b, page


def secret_affiche(page) -> str:
    s = page.inner_text('.qr-secret').replace(' ', '')
    assert page.locator('.qr svg').count() == 1, 'QR code absent'
    assert page.locator('.qr svg script, .qr svg foreignObject').count() == 0
    uri = page.text_content('.qr-bloc details code')
    assert uri.startswith('otpauth://totp/kbmc%20%28') and f'secret={s}' in uri, uri
    return s


def garder_secret(s: str):
    f = os.environ.get('KBMC_TOTP_FICHIER')
    if f:
        fd = os.open(f, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, 'w') as h:
            h.write(s + '\n')


def connexion(page, utilisateur, mdp, code=None):
    page.fill('#u', utilisateur)
    page.fill('#p', mdp)
    if code:
        page.fill('#o', code)
    page.click('#f button')


def assistant(page, captures=True):
    """Étapes 4 à 6 du premier démarrage : Machine (valeurs gardées), Accès centralisé (passé), Terminé."""
    page.wait_for_selector('#b-garder', timeout=20000)
    assert page.locator('.frise li.actif').count() == 1
    if captures:
        capturer(page, 'assistant-machine')
    page.click('#b-garder')
    page.wait_for_selector('#b-passer')
    if captures:
        capturer(page, 'assistant-acces')
    page.click('#b-passer')
    page.wait_for_selector('#b-fin')
    if captures:
        capturer(page, 'assistant-fin')
    page.click('#b-fin')


def attendre_tableau(page):
    page.wait_for_selector('#page h1', timeout=20000)
    moi = page.evaluate("fetch('/api/v1/me').then(r => r.json())")
    print('session :', moi['utilisateur'], 'role', moi['role'], 'totp', moi['totp'])
    return moi


def main():
    with sync_playwright() as p:
        b, page = ouvrir(p)
        if MODE == 'mdp-seul':
            utilisateur, mdp = ARGS[:2]
            assert not public()['installation']
            assert page.input_value('#u') == utilisateur, 'identifiant non prérempli'
            capturer(page, 'connexion')
            connexion(page, utilisateur, mdp)
            page.wait_for_selector('#b-tard', timeout=20000)          # mot de passe de l'OVF : changement proposé
            capturer(page, 'mdp-ovf-propose')
            page.click('#b-tard')
            assistant(page)
            moi = attendre_tableau(page)
            assert moi['totp'] is False and moi['mdp_ovf'] is True
            page.screenshot(path=os.path.join(CAP, 'tableau-mdp-seul-fr.png'))
        elif MODE == 'totp-ovf':
            utilisateur, mdp = ARGS[:2]
            connexion(page, utilisateur, mdp)
            page.wait_for_selector('.qr svg', timeout=20000)
            capturer(page, 'totp-premiere-connexion')
            s = secret_affiche(page)
            page.fill('#o', '000000')
            page.click('#f button')
            page.wait_for_selector('#err:not(:empty)')
            print('code faux :', page.inner_text('#err'))
            page.fill('#o', crypto.totp_code(s))
            page.click('#f button')
            page.wait_for_selector('#b-tard', timeout=20000)
            page.click('#b-tard')
            assistant(page, captures=False)
            moi = attendre_tableau(page)
            assert moi['totp'] is True
            garder_secret(s)
            page.evaluate("document.querySelector('.menu-util').open = true")
            page.click('#b-deco')
            page.wait_for_selector('#f')
            connexion(page, utilisateur, mdp)
            page.wait_for_selector('#bloc-totp:not([hidden])')
            capturer(page, 'connexion-code-exige')
            page.fill('#u', utilisateur)
            page.fill('#p', mdp)
            page.fill('#o', crypto.totp_code(s))
            page.click('#f button')
            page.wait_for_selector('#b-tard, #page h1', timeout=20000)
            print('connexion avec code : ok')
        elif MODE == 'enrolement':
            code, mdp = ARGS[:2]
            avec = '--sans-totp' not in ARGS
            pub = public()
            assert pub['installation'], 'un compte existe déjà'
            capturer(page, 'enrolement-code')
            page.fill('#code', '0000-0000-0000-0000')
            page.click('#f button')
            page.wait_for_selector('#err:not(:empty)')
            print('code faux :', page.inner_text('#err'))
            page.fill('#code', code)
            page.click('#f button')
            page.wait_for_selector('#avec', timeout=20000)
            assert page.is_checked('#avec'), 'case TOTP non cochée d\'office'
            capturer(page, 'enrolement-compte')
            utilisateur = page.input_value('#u')
            page.fill('#m1', mdp)
            page.fill('#m2', mdp)
            if avec:
                s = secret_affiche(page)
                page.fill('#o', crypto.totp_code(s))
            else:
                page.uncheck('#avec')
                assert page.locator('#bloc-totp').is_hidden()
            page.click('#f button')
            page.wait_for_selector('#b-garder', timeout=20000)          # session ouverte : suite de l'assistant
            print('compte créé :', utilisateur, '—', page.inner_text('#info'))
            assert not public()['installation']
            if avec:
                garder_secret(s)
            assistant(page)
            moi = attendre_tableau(page)
            assert moi['totp'] is avec and moi['mdp_ovf'] is False
            page.evaluate("document.querySelector('.menu-util').open = true")
            page.click('#b-deco')
            page.wait_for_selector('#f')
            connexion(page, utilisateur, mdp)
            if avec:
                page.wait_for_selector('#bloc-totp:not([hidden])')
                capturer(page, 'connexion-code-exige')
                page.fill('#p', mdp)
                page.fill('#o', crypto.totp_code(s))
                page.click('#f button')
            moi = attendre_tableau(page)
            print('reconnexion : ok')
        elif MODE == 'pages':
            utilisateur, mdp = ARGS[:2]
            f = os.environ.get('KBMC_TOTP_FICHIER')
            code = crypto.totp_code(open(f).read().strip()) if f and os.path.exists(f) else None
            connexion(page, utilisateur, mdp)
            page.wait_for_selector('#page h1, #b-tard, #b-garder, #bloc-totp:not([hidden])', timeout=20000)
            if page.locator('#bloc-totp:not([hidden])').count():
                if code is None:
                    sys.exit('code TOTP exigé : donner KBMC_TOTP_FICHIER')
                page.fill('#o', code)
                page.click('#f button')
            page.wait_for_selector('#page h1, #b-tard, #b-garder', timeout=20000)
            if page.locator('#b-tard').count():
                page.click('#b-tard')
                page.wait_for_selector('#page h1, #b-garder', timeout=20000)
            if page.locator('#b-garder').count():
                assistant(page, captures=False)
            attendre_tableau(page)
            for route in ('access', 'settings', 'system', 'updates', 'config', 'alerts', 'logs', 'audit', 'ports',
                          'about', 'account', 'tableau'):
                page.goto(f'{URL}/#/{route}')
                page.wait_for_selector('#page h1', timeout=20000)
                page.wait_for_timeout(800)
                capturer(page, f'page-{route}')
            ouvrir_menu = lambda pg: pg.evaluate("document.querySelector('.menu-util').open = true")  # noqa: E731
            capturer(page, 'menu-utilisateur', ouvrir_menu)
            liens = page.eval_on_selector_all('.cote nav a', 'l => l.map(a => a.getAttribute("href"))')
            print('menu :', ' '.join(liens))
        else:
            sys.exit(__doc__)
        b.close()


if __name__ == '__main__':
    main()
