"""Page « Ports » : le tableau des flux (kbmc/ports.py) correspond aux valeurs réelles du code (modèle de
configuration, pare-feu de l'OVA, ports d'écoute calculés), la documentation générée est à jour, et l'API rend la
page en français et en anglais."""
import importlib.util
import re
from pathlib import Path

from kbmc import configfile as cf, ports

RACINE = Path(__file__).resolve().parent.parent


def flux(i):
    return next(f for f in ports.FLUX if f['id'] == i)


def test_ports_bmc_egaux_aux_defauts_du_modele():
    s = cf.BmcServices()
    assert flux('bmc-https')['port'] == str(s.https_port) and flux('bmc-https')['proto'] == 'TCP'
    assert flux('bmc-ssh')['port'] == str(s.ssh_port) and flux('bmc-ssh')['proto'] == 'TCP'
    assert flux('bmc-ipmi')['port'] == str(s.ipmi_port) and flux('bmc-ipmi')['proto'] == 'UDP'
    assert flux('vcenter')['port'] == str(cf.Hypervisor.model_fields['port'].default)


def test_pare_feu_ova_egal_au_tableau():
    t = (RACINE / 'appliance' / 'nftables.conf').read_text()
    tcp = set(map(int, re.search(r'set ports_tcp \{[^}]*elements = \{ ([^}]*) \}', t).group(1).split(',')))
    udp = set(map(int, re.search(r'set ports_udp \{[^}]*elements = \{ ([^}]*) \}', t).group(1).split(',')))
    entrants = {(int(f['port']), f['proto']) for f in ports.FLUX if f['sens'] == 'in' and f['port'].isdigit()}
    assert entrants == {(p, 'TCP') for p in tcp} | {(p, 'UDP') for p in udp}


def test_ports_ecoute_suivent_la_configuration(app):
    cfg, _ = app.copie()
    assert ports.ports_ecoute(cfg) == ({22, 443}, {623})
    b = cfg.bmcs[0]
    b.services.https_port, b.services.ssh_port, b.services.ipmi_port = 8443, 2222, 1623
    assert ports.ports_ecoute(cfg, '0.0.0.0:9443') == ({22, 443, 8443, 2222, 9443}, {623, 1623})
    b.services.ssh = False
    b.services.ipmi_lan = False
    assert ports.ports_ecoute(cfg) == ({22, 443, 8443}, {623})


def test_toutes_les_colonnes_dans_les_deux_langues():
    for langue in ('fr', 'en'):
        for x in ports.lignes(langue):
            assert all(str(x[c]).strip() for c in ports.COLONNES), x
            assert x['proto'] in ('TCP', 'UDP', 'TCP+UDP', 'ICMP')
    assert ports.lignes('fr')[0]['svc'] != ports.lignes('en')[0]['svc']


def test_documentation_generee_a_jour():
    spec = importlib.util.spec_from_file_location('gen_ports', RACINE / 'tools' / 'docs' / 'ports.py')
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    for chemin, attendu in m.generer().items():
        assert (RACINE / chemin).read_text(encoding='utf-8') == attendu, \
            f'{chemin} périmé : relancer python3 tools/docs/ports.py'


def test_api_ports(adm):
    for langue in ('fr', 'en'):
        r = adm.get(f'/api/ports?langue={langue}')
        assert r.status_code == 200, r.text
        d = r.json()
        assert len(d['flux']) == len(ports.FLUX) and len(d['modes']) == 3
        for m in d['modes']:
            s = adm.get(m['svg'] + '&theme=sombre')
            assert s.status_code == 200 and s.headers['content-type'] == 'image/svg+xml' and '<svg' in s.text
        assert d['ecoutes'] == {'tcp': [22, 443], 'udp': [623]}
        assert 'table inet kbmc' in d['nftables']
    assert adm.get('/api/ports?langue=de').status_code == 400
    assert adm.get('/api/ports/autre.svg').status_code == 404


SS_APPLIANCE = '''\
udp   UNCONN 0      0           192.0.2.21:623        0.0.0.0:*    users:(("python3",pid=612,fd=14))
udp   UNCONN 0      0        127.0.0.54:53           0.0.0.0:*
tcp   LISTEN 0      100         192.0.2.21:443        0.0.0.0:*    users:(("python3",pid=612,fd=12))
tcp   LISTEN 0      100         192.0.2.21:22         0.0.0.0:*    users:(("python3",pid=612,fd=13))
tcp   LISTEN 0      100         192.0.2.10:443        0.0.0.0:*    users:(("python3",pid=612,fd=9))
tcp   LISTEN 0      4096     [::1]%lo:631            [::]:*
'''


def test_releve_ss_lu_et_compare_au_tableau(app):
    cfg, _ = app.copie()
    lignes = ports.lire_ss(SS_APPLIANCE)
    assert {'proto': 'UDP', 'adresse': '192.0.2.21', 'port': 623, 'processus': 'python3'} in lignes
    assert {'proto': 'TCP', 'adresse': '::1', 'port': 631, 'processus': ''} in lignes
    assert len(lignes) == 6
    d = ports.comparer(lignes, cfg)
    assert d['manquants'] == [] and d['inattendus'] == []          # bouclage exclu, tout le reste au tableau
    d = ports.comparer(ports.lire_ss(SS_APPLIANCE.replace(':22 ', ':2222 ') + 'tcp LISTEN 0 5 0.0.0.0:8080 0.0.0.0:*\n'),
                       cfg)
    assert d['manquants'] == [{'proto': 'TCP', 'port': 22}]
    assert d['inattendus'] == [{'proto': 'TCP', 'port': 2222}, {'proto': 'TCP', 'port': 8080}]


def test_releve_ss_reel_lisible():
    import shutil
    import subprocess
    if not shutil.which('ss'):
        return
    r = subprocess.run(ports.SS, capture_output=True, text=True, timeout=10)
    nb = sum(1 for x in r.stdout.splitlines() if x.split()[:1] in (['tcp'], ['udp']))
    assert len(ports.lire_ss(r.stdout)) == nb


def test_api_releve(adm, monkeypatch):
    import subprocess
    from types import SimpleNamespace
    vrai = subprocess.run
    monkeypatch.setattr(subprocess, 'run', lambda cmd, **k: SimpleNamespace(returncode=0, stdout=SS_APPLIANCE, stderr='')
                        if cmd == ports.SS else vrai(cmd, **k))
    d = adm.get('/api/ports/releve').json()
    assert d['commande'] == 'ss -H -tulpn' and len(d['lignes']) == 6 and d['manquants'] == [] and d['inattendus'] == []
    monkeypatch.setattr(subprocess, 'run', lambda cmd, **k: SimpleNamespace(returncode=1, stdout='', stderr='erreur'))
    r = adm.get('/api/ports/releve', headers={'Accept-Language': 'en'})
    assert r.status_code == 503


def test_image_sans_llmnr_ni_mdns():
    """LLMNR (5355) et mDNS (5353) de systemd-resolved sont coupés dans l'image : ils écouteraient hors du tableau."""
    s = (RACINE / 'appliance' / 'configurer-systeme.sh').read_text()
    assert 'LLMNR=no' in s and 'MulticastDNS=no' in s
