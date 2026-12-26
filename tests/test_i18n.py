"""Traduction : catalogue des messages de l'appliance et contrôle automatique des interfaces (tools/i18n-check.py)."""
import subprocess
import sys
from pathlib import Path

from kbmc.messages import traduire

RACINE = Path(__file__).resolve().parents[1]


def test_messages_fr_en():
    assert traduire('Identifiant, mot de passe ou code refusé.', 'en') == 'Invalid user name, password or code.'
    assert traduire('Identifiant, mot de passe ou code refusé.', 'fr') == 'Identifiant, mot de passe ou code refusé.'
    assert traduire('datastore ds1 introuvable ou hors périmètre', 'en') == 'datastore ds1 not found or out of scope'
    # message imbriqué et message composé « a; b »
    assert traduire('certificat : la clé privée ne correspond pas au certificat', 'en') == \
        'certificate: the private key does not match the certificate'
    assert traduire('bmcs.0.vm : Value error, VM prod_x liée à deux BMC; x : Field required', 'fr') == \
        'bmcs.0.vm : VM prod_x liée à deux BMC; x : champ obligatoire'
    assert traduire('bmcs.0.vm : Value error, VM prod_x liée à deux BMC', 'en') == 'bmcs.0.vm: VM prod_x linked to two BMCs'
    # texte inconnu : rendu tel quel
    assert traduire('Server is already powered ON.', 'en') == 'Server is already powered ON.'


def test_erreur_bmc_en_anglais():
    from kbmc.engine import ErreurBmc
    e = ErreurBmc('serveur injoignable : VM prod_x introuvable', 'Base.1.12.InternalError', 503)
    assert e.message == 'server unreachable: VM prod_x not found'
    assert e.message_source.startswith('serveur injoignable')


def test_controle_i18n():
    r = subprocess.run([sys.executable, str(RACINE / 'tools' / 'i18n-check.py')], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
