#!/usr/bin/env python3
"""Pilotage de l'API d'administration d'une appliance kbmc (essais réels, sans navigateur).

  KBMC_ADMIN_PASSWORD=... python3 tools/essais/appliance.py URL etat
  ... URL hyperviseur ID ADRESSE UTILISATEUR DATASTORE PREFIXE HOTE CENTRE   (mot de passe : KBMC_VC_PASSWORD)
  ... URL bmc ID HYPERVISEUR VM IP/PREFIXE PASSERELLE NOM [SOLUTION]          (solution : idrac9 par défaut ; compte,
                                                                              modèle et licence avec média : valeurs de
                                                                              la solution ; mot de passe : KBMC_BMC_PASSWORD
                                                                              sinon celui de la solution ; Service Tag :
                                                                              KBMC_SERVICE_TAG, sinon tiré au sort)
  ... URL supprimer-bmc ID
  ... URL supprimer-hyperviseur ID

Le certificat TLS de l'hyperviseur est épinglé : son empreinte est lue par l'appliance puis renvoyée à l'enregistrement.
Le compte est « admin » (variable KBMC_ADMIN_USER pour un autre) ; la langue des messages : KBMC_LANGUE (fr | en).
"""
import http.cookiejar
import json
import os
import ssl
import sys
import urllib.request

URL, CMD, *A = sys.argv[1:]
CTX = ssl._create_unverified_context()          # certificat auto-signé de l'appliance d'essai
JAR = http.cookiejar.CookieJar()
OUV = urllib.request.build_opener(urllib.request.HTTPSHandler(context=CTX), urllib.request.HTTPCookieProcessor(JAR))
CSRF = ''


def api(methode, chemin, corps=None):
    h = {'Content-Type': 'application/json', 'X-Kbmc': CSRF, 'X-Kbmc-Langue': os.environ.get('KBMC_LANGUE', 'fr')}
    r = urllib.request.Request(URL + chemin, method=methode, headers=h,
                               data=json.dumps(corps).encode() if corps is not None else None)
    try:
        with OUV.open(r, timeout=300) as rep:
            return json.loads(rep.read() or b'{}')
    except urllib.error.HTTPError as e:
        sys.exit(f'{methode} {chemin} : HTTP {e.code} {e.read().decode(errors="replace")}')


d = api('POST', '/api/connexion', {'utilisateur': os.environ.get('KBMC_ADMIN_USER', 'admin'),
                                   'mot_de_passe': os.environ['KBMC_ADMIN_PASSWORD']})
CSRF = d['csrf']
if CMD == 'etat':
    print(json.dumps(api('GET', '/api/etat'), indent=1, ensure_ascii=False))
elif CMD == 'hyperviseur':
    hid, adresse, utilisateur, datastore, prefixe, hote, centre = A
    e = api('POST', '/api/hyperviseurs/empreinte', {'adresse': adresse, 'port': 443})['empreinte']
    print('empreinte', e)
    r = api('POST', '/api/hyperviseurs', {'id': hid, 'adresse': adresse, 'port': 443, 'utilisateur': utilisateur,
                                          'mot_de_passe': os.environ['KBMC_VC_PASSWORD'], 'empreinte': e,
                                          'prefixe': prefixe, 'hotes': [hote] if hote else [], 'centres': [centre] if centre else [],
                                          'datastore': datastore})
    print(json.dumps(r, indent=1, ensure_ascii=False))
elif CMD == 'supprimer-hyperviseur':
    print(api('DELETE', f'/api/hyperviseurs/{A[0]}'))
elif CMD == 'bmc':
    bid, hyp, vm, adresse, passerelle, nom = A[:6]
    solution = A[6] if len(A) > 6 else 'idrac9'
    p = api('GET', f'/api/bmcs/proposition?solution={solution}')
    print(json.dumps(api('POST', '/api/bmcs/verifier-ip', {'adresse': adresse}), ensure_ascii=False))
    r = api('POST', '/api/bmcs', {'id': bid, 'hyperviseur': hyp, 'vm': vm, 'adresse': adresse, 'passerelle': passerelle,
                                  'nom': nom, 'solution': solution, 'utilisateur': p['utilisateur'],
                                  'mot_de_passe': os.environ.get('KBMC_BMC_PASSWORD') or p['mot_de_passe'],
                                  'modele': p['modeles'][0], 'licence': p['licences'][-1]['id'],
                                  'service_tag': os.environ.get('KBMC_SERVICE_TAG', '')})
    print(json.dumps(r, indent=1, ensure_ascii=False))
elif CMD == 'supprimer-bmc':
    print(api('DELETE', f'/api/bmcs/{A[0]}'))
else:
    sys.exit(__doc__)
