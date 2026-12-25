import asyncio
import time

import asyncssh

from kbmc import racadm, sshd


def r(sim, ligne, role='Administrator'):
    return racadm.executer(sim, ligne, 'root', role)


def test_getsysinfo(sim):
    t, c = r(sim, 'racadm getsysinfo')
    assert c == 0 and 'Service Tag             = 7KX4Q2B' in t and 'PowerEdge R650' in t


def test_serveraction(app, sim):
    t, c = r(sim, 'serveraction powerup')
    assert c == 0 and app.factice.on
    sim._invalider()
    assert 'ON' in r(sim, 'serveraction powerstatus')[0]
    t, c = r(sim, 'serveraction powerup')
    assert c == 1 and 'PSU501' in t
    assert r(sim, 'serveraction powerdown')[1] == 0 and not app.factice.on


def test_remoteimage_et_premier_demarrage(app, sim, serveur_iso):
    t, c = r(sim, f'remoteimage -c -l {serveur_iso}/test.iso')
    assert c == 0, t
    assert app.factice.iso
    assert 'Enabled' in r(sim, 'remoteimage -s')[0]
    assert r(sim, 'set iDRAC.ServerBoot.FirstBootDevice VCD-DVD')[1] == 0
    assert r(sim, 'set iDRAC.ServerBoot.BootOnce Enabled')[1] == 0
    assert app.factice.ordre == 'cd'
    assert 'FirstBootDevice=VCD-DVD' in r(sim, 'get iDRAC.ServerBoot')[0]
    r(sim, 'serveraction powerup')
    assert app.factice.gestes[-1].startswith('allumer ordre=cd')
    assert app.factice.ordre == 'cd'               # gardé pendant le POST de la VM
    time.sleep(0.5)
    assert app.factice.ordre is None
    assert r(sim, 'remoteimage -d')[1] == 0 and app.factice.iso is None


def test_bios_job(app, sim):
    t, c = r(sim, 'set BIOS.ProcSettings.ProcVirtualization Disabled')
    assert c == 0 and 'pending' in t
    assert 'Pending Value=Disabled' in r(sim, 'get BIOS.ProcSettings.ProcVirtualization')[0]
    t, c = r(sim, 'jobqueue create BIOS.Setup.1-1 -r pwrcycle')
    assert c == 0 and 'JID_' in t
    assert 'ProcVirtualization=Disabled' in r(sim, 'get BIOS.ProcSettings.ProcVirtualization')[0]
    assert 'Status=Completed' in r(sim, 'jobqueue view')[0]


def test_droits_et_inconnu(sim):
    assert 'RAC0216' in r(sim, 'serveraction powerup', 'ReadOnly')[0]
    assert r(sim, 'getsysinfo', 'ReadOnly')[1] == 0
    assert 'Invalid subcommand' in r(sim, 'frobnicate')[0]


def test_lclog_et_sel(sim):
    r(sim, 'serveraction powerup')
    assert 'SeqNumber' in r(sim, 'lclog view -n 5')[0]
    assert r(sim, 'clrsel')[1] == 0


def test_ssh_reel(app, sim, tmp_path):
    async def go():
        srv = await sshd.demarrer(sim, '127.0.0.1', 0, str(tmp_path))
        port = srv.sockets[0].getsockname()[1]
        async with asyncssh.connect('127.0.0.1', port, username='root', password='calvin', known_hosts=None) as c:
            res = await c.run('racadm getversion')
            assert res.exit_status == 0 and 'iDRAC Version' in res.stdout
            res = await c.run('racadm frob')
            assert res.exit_status == 1
        try:
            async with asyncssh.connect('127.0.0.1', port, username='root', password='faux', known_hosts=None):
                raise AssertionError('mot de passe faux accepté')
        except asyncssh.PermissionDenied:
            pass
        srv.close()
    asyncio.run(go())
