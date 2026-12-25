"""CLI SMASH CLP (iLO) et CLI Lenovo (XCC, IMM2) : lecture, alimentation, média virtuel monté sur la VM, démarrage
unique, droits."""
import time

from kbmc import lenovo_cli, smash


def attendre_media(sim, delai=10):
    t = time.time()
    while sim.media('1')['etat'] not in ('connecte', 'deconnecte') and time.time() - t < delai:
        time.sleep(0.05)


def test_smash_show_et_power(persona_client, app):
    sim, _ = persona_client('ilo5')
    e = smash.Etat()
    s, c = smash.executer(sim, 'show /system1', 'Administrator', 'Administrator', e)
    assert c == 0 and 'status=0' in s and 'status_tag=COMMAND COMPLETED' in s and sim.cfg.service_tag in s
    s, c = smash.executer(sim, 'power', 'Administrator', 'Administrator', e)
    assert 'server power is currently: Off' in s
    s, c = smash.executer(sim, 'power on', 'Administrator', 'Administrator', e)
    assert c == 0 and app.factice.on
    s, c = smash.executer(sim, 'cd /map1', 'Administrator', 'Administrator', e)
    s, c = smash.executer(sim, 'show firmware1 version', 'Administrator', 'Administrator', e)
    assert f'version={sim.cfg.firmware}' in s
    s, c = smash.executer(sim, 'frobnicate', 'Administrator', 'Administrator', e)
    assert c == 1 and 'COMMAND NOT RECOGNIZED' in s and not smash.implemente(s)


def test_smash_vm_cdrom(persona_client, app, serveur_iso):
    sim, _ = persona_client('ilo6')
    s, c = smash.executer(sim, f'vm cdrom insert {serveur_iso}/test.iso', 'Administrator', 'Administrator')
    assert c == 0, s
    attendre_media(sim)
    assert app.factice.iso
    smash.executer(sim, 'vm cdrom set boot_once', 'Administrator', 'Administrator')
    assert sim.etat['boot']['target'] == 'Cd' and sim.etat['boot']['enabled'] == 'Once'
    s, _ = smash.executer(sim, 'vm cdrom get', 'Administrator', 'Administrator')
    assert 'Boot Option = BOOT_ONCE' in s and 'Image Inserted = Connected' in s
    s, _ = smash.executer(sim, 'show /map1/oemHPE_vm1/cddr1', 'Administrator', 'Administrator')
    assert 'oemHPE_boot=once' in s and 'oemHPE_connect=Yes' in s
    s, c = smash.executer(sim, 'vm cdrom eject', 'Administrator', 'Administrator')
    assert c == 0 and not app.factice.iso


def test_smash_droits(persona_client):
    sim, _ = persona_client('ilo7')
    s, c = smash.executer(sim, 'power on', 'lecteur', 'ReadOnly')
    assert c == 1 and 'Insufficient privilege' in s
    assert smash.executer(sim, 'show /map1', 'lecteur', 'ReadOnly')[1] == 0


def test_lenovo_power_vpd(persona_client, app):
    sim, _ = persona_client('xcc2')
    s, c = lenovo_cli.executer(sim, 'power state', 'USERID', 'Administrator')
    assert 'Power: Off' in s
    assert lenovo_cli.executer(sim, 'power on', 'USERID', 'Administrator') == ('ok\n', 0) and app.factice.on
    s, _ = lenovo_cli.executer(sim, 'vpd sys', 'USERID', 'Administrator')
    assert sim.cfg.service_tag in s and sim.fam.mtm(sim) in s
    s, _ = lenovo_cli.executer(sim, 'vpd bmc', 'USERID', 'Administrator')
    assert sim.cfg.firmware in s


def test_lenovo_rdmount(persona_client, app, serveur_iso):
    for sol in ('xcc', 'imm2'):
        sim, _ = persona_client(sol)
        opt = '-map -t http' if sol == 'xcc' else '-r -t nfs'
        s, c = lenovo_cli.executer(sim, f'rdmount {opt} -l {serveur_iso}/test.iso', 'USERID', 'Administrator')
        assert c == 0, s
        attendre_media(sim)
        assert app.factice.iso
        s, _ = lenovo_cli.executer(sim, 'rdmount -maplist', 'USERID', 'Administrator')
        assert 'test.iso' in s
        assert lenovo_cli.executer(sim, 'rdmount -unmap 1', 'USERID', 'Administrator')[1] == 0
        assert not app.factice.iso


def test_lenovo_pxeboot_asu(persona_client):
    sim, _ = persona_client('xcc')
    assert lenovo_cli.executer(sim, 'pxeboot -en 1', 'USERID', 'Administrator')[1] == 0
    assert sim.etat['boot']['target'] == 'Pxe'
    s, c = lenovo_cli.executer(sim, 'asu show BootModes.SystemBootMode', 'USERID', 'Administrator')
    assert c == 0 and 'BootModes.SystemBootMode=' in s
    s, c = lenovo_cli.executer(sim, 'inconnue', 'USERID', 'Administrator')
    assert c == 1 and not lenovo_cli.implemente(s)


def test_smash_toutes_les_cibles_listees_existent(persona_client):
    """Chaque cible annoncée par « show » répond elle-même à « show » (arbre SMASH sans branche morte)."""
    from kbmc import smash
    sim, _ = persona_client('ilo6')
    etat = smash.Etat()
    a_voir, vus = ['/'], set()
    while a_voir:
        p = a_voir.pop()
        if p in vus:
            continue
        vus.add(p)
        sortie, code = smash.executer(sim, f'show {p}', 'Administrator', 'Administrator', etat)
        assert code == 0, (p, sortie)
        bloc = sortie.split('  Targets\n', 1)[1].split('  Properties', 1)[0] if '  Targets\n' in sortie else ''
        for c in bloc.split():
            if not c.startswith('record'):
                a_voir.append(p.rstrip('/') + '/' + c)
    assert '/system1/led1' in vus and '/map1/oemHPE_vm1/cddr1' in vus and len(vus) > 20
    assert smash.executer(sim, 'start /system1/led1', 'Administrator', 'Administrator', etat)[1] == 0
    assert sim.etat['identify'] is True
