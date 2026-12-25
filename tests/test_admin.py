"""API d'administration : création d'une BMC simulée, erreurs de validation rendues en 400 dans la langue demandée."""
import types

import pytest
from fastapi.testclient import TestClient

from kbmc import admin


def corps(**kw):
    d = {'id': 'srv-09', 'hyperviseur': 'vc1', 'vm': 'lab_kbmc-essai-09', 'adresse': '192.0.2.59/24',
         'passerelle': '192.0.2.254', 'nom': 'srv-09-idrac', 'utilisateur': 'root', 'mot_de_passe': 'calvin'}
    d.update(kw)
    return d


def test_creation_sans_service_tag(adm, app):
    r = adm.post('/api/bmcs', json=corps())
    assert r.status_code == 200, r.text
    b = next(x for x in app.config.bmcs if x.id == 'srv-09')
    assert len(b.service_tag) == 7 and b.vm.moid == 'vm-99'


def test_validation_400_traduite(adm):
    r = adm.post('/api/bmcs', json=corps(service_tag='abc'), headers={'X-Kbmc-Langue': 'en'})
    assert r.status_code == 400 and 'service_tag' in r.json()['erreur']
    r = adm.post('/api/bmcs', json=corps(mot_de_passe='a b'), headers={'X-Kbmc-Langue': 'en'})
    assert r.status_code == 400
    assert r.json()['erreur'] == 'root account password: 1 to 20 printable ASCII characters, no space'
    r = adm.post('/api/bmcs', json=corps(mot_de_passe='a b'), headers={'X-Kbmc-Langue': 'fr'})
    assert r.json()['erreur'].startswith('mot de passe du compte root : ')


@pytest.mark.parametrize('solution,utilisateur', [('ilo6', 'Administrator'), ('xcc2', 'USERID'), ('imm2', 'USERID'),
                                                  ('idrac10', 'root')])
def test_proposition_et_creation_autres_solutions(adm, app, solution, utilisateur):
    r = adm.get(f'/api/bmcs/proposition?solution={solution}')
    assert r.status_code == 200, r.text
    p = r.json()
    assert p['utilisateur'] == utilisateur and p['modeles'] and p['licences']
    assert {s['id'] for s in p['solutions']} >= {'idrac9', 'ilo5', 'ilo6', 'ilo7', 'xcc', 'xcc2', 'imm2'}
    r = adm.post('/api/bmcs', json=corps(solution=solution, utilisateur=utilisateur, mot_de_passe=p['mot_de_passe'],
                                         modele=p['modeles'][0], licence=p['licences'][-1]['id']))
    assert r.status_code == 200, r.text
    b = next(x for x in app.config.bmcs if x.id == 'srv-09')
    assert b.solution == solution and b.accounts[0].username == utilisateur


def test_solution_inconnue(adm):
    r = adm.get('/api/bmcs/proposition?solution=cmc', headers={'X-Kbmc-Langue': 'en'})
    assert r.status_code in (400, 404) and r.json()['erreur'] == 'unknown solution: cmc'


def test_a_propos_licence_source():
    from kbmc import VERSION
    c = TestClient(admin.creer(types.SimpleNamespace(config=None), types.SimpleNamespace(ip_admin='', erreurs=[],
                                                                                         ecoutes={})),
                   base_url='https://testserver')
    d = c.get('/api/apropos').json()
    assert d['version'] == VERSION and d['licence'] == 'AGPL-3.0-or-later'
    assert d['auteurs'] == {'fr': 'Gregory Roche et Claude Code', 'en': 'Gregory Roche and Claude Code'}
    t = c.get(d['licence_url'])
    assert t.status_code == 200 and 'GNU AFFERO GENERAL PUBLIC LICENSE' in t.text
    a = c.get(d['source_url'])
    assert a.status_code == 200 and a.headers['content-type'] == 'application/gzip'
    import io
    import tarfile
    noms = tarfile.open(fileobj=io.BytesIO(a.content)).getnames()
    assert f'kbmc-{VERSION}/LICENSE' in noms and f'kbmc-{VERSION}/kbmc/admin.py' in noms
    assert not any('__pycache__' in n or '/.local/' in n for n in noms)
    assert c.get('/source/kbmc-0.0.0.tar.gz').status_code == 404
