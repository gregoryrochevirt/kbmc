import json
import os

import pytest

from kbmc import configfile as cf

EX = os.path.join(os.path.dirname(__file__), '..', 'docs', 'exemples', 'kbmc-config-exemple.yaml')


def exemple():
    return cf.load(open(EX).read())


def test_aller_retour_yaml_json():
    c = exemple()
    assert cf.load(cf.dump_yaml(c)) == c
    assert cf.load(json.dumps(cf.to_dict(c))) == c


def test_secrets_chiffres_aller_retour():
    c = exemple()
    s = cf.Secrets(hypervisor_passwords={'vc1': 'p@ss'}, bmc_passwords={'srv-01': {'root': 'calvin'}})
    e = cf.encrypt_secrets(s, 'phrase de passe longue')
    texte = cf.dump_yaml(c.model_copy(update={'secrets': e}))
    assert 'calvin' not in texte and 'p@ss' not in texte
    c2 = cf.load(texte)
    assert cf.decrypt_secrets(c2.secrets, 'phrase de passe longue') == s
    with pytest.raises(cf.ConfigError):
        cf.decrypt_secrets(c2.secrets, 'mauvaise phrase')


def test_cles_en_double_refusees():
    with pytest.raises(cf.ConfigError):
        cf.parse_text('format: kbmc-config\nversion: 1\nsystem: {}\nsystem: {}\n')


def test_coherence_ip_et_vm_uniques():
    d = cf.to_dict(exemple())
    d['bmcs'][1]['network']['address'] = d['bmcs'][0]['network']['address']
    with pytest.raises(cf.ConfigError):
        cf.validate(d)
    d = cf.to_dict(exemple())
    d['bmcs'][1]['vm']['name'] = d['bmcs'][0]['vm']['name']
    with pytest.raises(cf.ConfigError):
        cf.validate(d)


def test_hyperviseur_inconnu():
    d = cf.to_dict(exemple())
    d['bmcs'][0]['vm']['hypervisor'] = 'absent'
    with pytest.raises(cf.ConfigError):
        cf.validate(d)


def test_diff_par_identifiant():
    a = cf.to_dict(exemple())
    b = json.loads(json.dumps(a))
    b['bmcs'][1]['license'] = 'basic'
    d = cf.diff(a, b)
    assert any('srv-02' in str(x['path']) and 'license' in str(x['path']) for x in d)
    assert cf.sections_changees(d) == ['bmcs']


def test_schema_publie_a_jour():
    publie = os.path.join(os.path.dirname(__file__), '..', 'docs', 'kbmc-config.schema.json')
    assert json.load(open(publie)) == cf.json_schema()
