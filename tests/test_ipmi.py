"""IPMI : ipmitool réel contre le serveur IPMI de la BMC simulée (sauté si ipmitool est absent)."""
import os
import shutil
import subprocess
import time

import pytest

from kbmc import ipmi

IPMITOOL = os.environ.get('KBMC_IPMITOOL') or shutil.which('ipmitool')
pytestmark = pytest.mark.skipif(not IPMITOOL, reason='ipmitool absent')


@pytest.fixture
def srv(sim):
    import random
    port = random.randint(20000, 40000)
    b = ipmi.BmcIpmi(sim, '127.0.0.1', port)
    ipmi.demarrer_boucle()
    yield port
    b.fermer()


def it(port, *args, user='root', mdp='calvin', suite=None):
    r = subprocess.run([IPMITOOL, '-I', 'lanplus', '-H', '127.0.0.1', '-p', str(port), '-U', user, '-P', mdp,
                        *(['-C', suite] if suite else []), *args], capture_output=True, text=True, timeout=30)
    time.sleep(0.2)          # actions sur la VM exécutées après la réponse IPMI (file d'actions de la BMC)
    return r.returncode, r.stdout + r.stderr


def test_mc_info(srv):
    c, t = it(srv, 'mc', 'info')
    assert c == 0, t
    assert 'Manufacturer ID           : 674' in t and 'Firmware Revision         : 7.10' in t
    assert it(srv, 'mc', 'info', suite='3')[0] == 0                 # suite 3 (HMAC-SHA1)
    assert it(srv, 'mc', 'info', mdp='faux')[0] != 0
    assert it(srv, 'mc', 'info', user='inconnu')[0] != 0


def test_power_et_bootdev(srv, app, sim):
    c, t = it(srv, 'chassis', 'bootdev', 'cdrom')
    assert c == 0, t
    assert app.factice.ordre == 'cd' and sim.etat['boot']['enabled'] == 'Once'
    c, t = it(srv, 'chassis', 'power', 'on')
    assert c == 0 and app.factice.on, t
    assert app.factice.gestes[-1].startswith('allumer ordre=cd')
    sim._invalider()
    assert 'Chassis Power is on' in it(srv, 'chassis', 'power', 'status')[1]
    c, t = it(srv, 'chassis', 'bootdev', 'pxe', 'options=persistent')
    assert c == 0 and sim.etat['boot'] == {**sim.etat['boot'], 'target': 'Pxe', 'enabled': 'Continuous'}, t
    assert it(srv, 'chassis', 'power', 'off')[0] == 0 and not app.factice.on


def test_lecture_seule_ipmi(srv, app, sim):
    cfg, sec = app.copie()
    cfg.bmcs[0].accounts[1].ipmi = True
    app.enregistrer(cfg, sec, 'test', 'ipmi')
    app._hyp['vc1'] = app.factice
    b2 = ipmi.BmcIpmi(app.bmc('srv-01'), '127.0.0.1', srv + 1)
    try:
        c, t = it(srv + 1, 'chassis', 'power', 'on', user='lecture', mdp='lecture1')
        assert c != 0 and not app.factice.on
        assert it(srv + 1, 'chassis', 'power', 'status', user='lecture', mdp='lecture1')[0] == 0
    finally:
        b2.fermer()


def test_redemarrage_bmc_meme_port(sim):
    """Arrêt puis redémarrage d'une BMC sur la même adresse (modification de configuration) : le port est repris."""
    import random
    port = random.randint(40001, 50000)
    b = ipmi.BmcIpmi(sim, '127.0.0.1', port)
    ipmi.demarrer_boucle()
    assert it(port, 'mc', 'info')[0] == 0
    b.fermer()
    assert it(port, 'mc', 'info')[0] != 0                           # arrêtée : muette
    b = ipmi.BmcIpmi(sim, '127.0.0.1', port)
    c, t = it(port, 'chassis', 'status')
    assert c == 0 and 'Power Restore Policy : previous' in t, t
    b.fermer()


def test_cycle_execute_une_fois(srv, app, sim):
    """Une requête « chassis power cycle » = un seul cycle sur la VM, même si l'hyperviseur est lent."""
    app.factice.on = True
    lent = app.factice.eteindre

    def eteindre_lent(vm):
        time.sleep(2.5)                              # au-delà du délai de retransmission d'ipmitool (1 s)
        return lent(vm)
    app.factice.eteindre = eteindre_lent
    sim._invalider()
    n = sum(g.startswith('allumer') for g in app.factice.gestes)
    c, t = it(srv, 'chassis', 'power', 'cycle')
    assert c == 0, t
    time.sleep(4)
    assert sum(g.startswith('allumer') for g in app.factice.gestes) == n + 1
