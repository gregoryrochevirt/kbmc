"""Page « Ports » : le tableau des flux (tools/docs/ports_data.py, source unique) correspond aux valeurs réelles du code
(modèle de configuration, pare-feu de l'OVA, ports d'écoute calculés), l'interface charge le composant Ports commun
et l'API rend les ports ouverts et le relevé interne. Les fichiers générés (schémas, docs, ports-data.js, ports.css)
sont contrôlés par tools/docs/test_ports_schemas.py (tests communs)."""
import re
import sys
from pathlib import Path

from kbmc import configfile as cf, ports

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / 'tools' / 'docs'))
from ports_data import DONNEES  # noqa: E402

ENTRANTS = ('admin', 'bmc-https', 'bmc-ssh', 'bmc-ipmi')


def flux(i):
    return next(f for f in DONNEES['flows'] if f['id'] == i)


def test_ports_bmc_egaux_aux_defauts_du_modele():
    s = cf.BmcServices()
    assert flux('bmc-https')['port'] == str(s.https_port) and flux('bmc-https')['proto'] == 'TCP'
    assert flux('bmc-ssh')['port'] == str(s.ssh_port) and flux('bmc-ssh')['proto'] == 'TCP'
    assert flux('bmc-ipmi')['port'] == str(s.ipmi_port) and flux('bmc-ipmi')['proto'] == 'UDP'
    assert flux('vcenter')['port'] == str(cf.Hypervisor.model_fields['port'].default)
    assert flux('syslog')['port'] == str(cf.Syslog.model_fields['port'].default)


def test_pare_feu_ova_egal_au_tableau():
    t = (RACINE / 'appliance' / 'nftables.conf').read_text()
    tcp = set(map(int, re.search(r'set ports_tcp \{[^}]*elements = \{ ([^}]*) \}', t).group(1).split(',')))
    udp = set(map(int, re.search(r'set ports_udp \{[^}]*elements = \{ ([^}]*) \}', t).group(1).split(',')))
    entrants = {(int(flux(i)['port']), flux(i)['proto']) for i in ENTRANTS}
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


def test_interface_charge_le_composant_commun():
    """CSP style-src 'self' : feuille ports.css chargée par index.html, données sans CSS ni <style>."""
    st = RACINE / 'kbmc' / 'static' / 'admin'
    assert '/static/ports.css' in (st / 'index.html').read_text()
    js = (st / 'app.js').read_text()
    assert "'/static/ports-view.js'" in js and "'/static/ports-data.js'" in js and 'PortsView.render' in js
    data = (st / 'ports-data.js').read_text()
    assert data.startswith('// Généré') and '<style' not in data and '"css"' not in data
    assert not re.search(r'\b(nft|iptables|ufw|firewall-cmd|netsh)\b', js[js.index('P.ports'):js.index('P.about')])


def test_api_ports(adm):
    r = adm.get('/api/ports')
    assert r.status_code == 200, r.text
    assert r.json() == {'ecoutes': {'tcp': [22, 443], 'udp': [623]}}
    for f in ('ports-view.js', 'ports-data.js', 'ports.css'):
        assert adm.get(f'/static/{f}').status_code == 200, f
    assert adm.get('/api/ports/alias.svg').status_code == 404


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
