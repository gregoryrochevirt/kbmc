"""Redfish des familles HPE (iLO 5/6/7) et Lenovo (XCC, XCC2, IMM2) : service racine et OEM, parcours d'installation
(média virtuel monté sur la VM, démarrage unique, mise sous tension), comptes, journaux, chemins propres à chaque
famille."""
import base64
import time

import pytest

SYS, MGR = '/redfish/v1/Systems/1', '/redfish/v1/Managers/1'


def auth(u, p):
    return {'Authorization': 'Basic ' + base64.b64encode(f'{u}:{p}'.encode()).decode()}


def attendre_media(sim, delai=10):
    t = time.time()
    while sim.media('1')['etat'] not in ('connecte', 'deconnecte') and time.time() - t < delai:
        time.sleep(0.05)


@pytest.mark.parametrize('sol,slash', [('ilo5', True), ('ilo6', False), ('ilo7', False)])
def test_ilo_racine_et_oem(persona_client, sol, slash):
    sim, c = persona_client(sol)
    r = c.get('/redfish/v1/')
    assert r.status_code == 200
    j = r.json()
    assert j['Vendor'] == 'HPE' and j['Oem']['Hpe']['Manager'][0]['ManagerType'] == sim.persona.nom
    assert j['Oem']['Hpe']['Moniker']['PRODGEN'] == sim.persona.nom
    assert j['Systems']['@odata.id'].endswith('/') == slash
    A = auth(*sim.persona.compte)
    s = c.get(SYS, headers=A).json()
    assert s['Manufacturer'] == 'HPE' and 'HpeComputerSystemExt.PowerButton' in str(s['Oem']['Hpe']['Actions'])
    assert c.get('/REDFISH/V1/systems/1/', headers=A).status_code == 200            # insensible à la casse
    m = c.get(MGR, headers=A).json()
    assert m['FirmwareVersion'].startswith(sim.persona.nom)
    assert c.get(f'{MGR}/LicenseService/1', headers=A).json()['License'].startswith('iLO')


def test_ilo_installation_par_oem(persona_client, app, serveur_iso):
    sim, c = persona_client('ilo5')
    A = auth(*sim.persona.compte)
    h = app.factice
    vm = c.get(f'{MGR}/VirtualMedia/2', headers=A).json()
    assert vm['MediaTypes'] == ['CD', 'DVD'] and vm['Inserted'] is False
    r = c.post(f'{MGR}/VirtualMedia/2/Actions/Oem/Hpe/HpeiLOVirtualMedia.InsertVirtualMedia',
               json={'Image': f'{serveur_iso}/test.iso'}, headers=A)
    assert r.status_code == 200, r.text
    attendre_media(sim)
    assert h.iso and h.iso.endswith('.iso')
    r = c.patch(f'{MGR}/VirtualMedia/2', json={'Oem': {'Hpe': {'BootOnNextServerReset': True}}}, headers=A)
    assert r.status_code == 200
    assert sim.etat['boot'] == dict(sim.etat['boot'], target='Cd', enabled='Once')
    assert c.get(f'{MGR}/VirtualMedia/2', headers=A).json()['Oem']['Hpe']['BootOnNextServerReset'] is True
    r = c.post(f'{SYS}/Actions/Oem/Hpe/HpeComputerSystemExt.PowerButton', json={'PushType': 'Press'}, headers=A)
    assert r.status_code == 200 and h.on
    r = c.post(f'{MGR}/VirtualMedia/2/Actions/VirtualMedia.EjectMedia', json={}, headers=A)
    assert r.status_code == 200 and not h.iso


def test_ilo_comptes_oem(persona_client):
    sim, c = persona_client('ilo6')
    A = auth(*sim.persona.compte)
    r = c.post('/redfish/v1/AccountService/Accounts', headers=A,
               json={'UserName': 'operateur', 'Password': 'Secret-123',
                     'Oem': {'Hpe': {'LoginName': 'operateur', 'Privileges': {'LoginPriv': True,
                                                                             'RemoteConsolePriv': True}}}})
    assert r.status_code == 201, r.text
    assert r.json()['Oem']['Hpe']['LoginName'] == 'operateur'
    assert c.get(SYS, headers=auth('operateur', 'Secret-123')).status_code == 200


def test_ilo_journaux(persona_client):
    sim, c = persona_client('ilo7')
    A = auth(*sim.persona.compte)
    assert c.get(f'{SYS}/LogServices/IML/Entries', headers=A).status_code == 200
    assert c.get(f'{MGR}/LogServices/IEL/Entries', headers=A).status_code == 200
    assert c.post(f'{SYS}/LogServices/IML/Actions/LogService.ClearLog', json={}, headers=A).status_code == 200


@pytest.mark.parametrize('sol', ['xcc', 'xcc2'])
def test_xcc_installation(persona_client, app, serveur_iso, sol):
    sim, c = persona_client(sol)
    A = auth(*sim.persona.compte)
    h = app.factice
    j = c.get('/redfish/v1', headers=A).json()
    assert j['Vendor'] == 'Lenovo' and j['Oem']['Lenovo']['FirmwareVersion']
    l = c.get(f'{MGR}/VirtualMedia', headers=A).json()
    ids = [x['@odata.id'].rsplit('/', 1)[-1] for x in l['Members']]
    assert ids[:4] == ['EXT1', 'EXT2', 'EXT3', 'EXT4'] and 'RDOC1' in ids
    r = c.post(f'{MGR}/VirtualMedia/EXT1/Actions/VirtualMedia.InsertMedia',
               json={'Image': f'{serveur_iso}/test.iso', 'Inserted': True, 'WriteProtected': True}, headers=A)
    assert r.status_code == 200, r.text
    attendre_media(sim)
    assert h.iso
    r = c.patch(SYS, json={'Boot': {'BootSourceOverrideTarget': 'Cd', 'BootSourceOverrideEnabled': 'Once'}}, headers=A)
    assert r.status_code == 200
    assert c.post(f'{SYS}/Actions/ComputerSystem.Reset', json={'ResetType': 'On'}, headers=A).status_code == 200
    assert h.on
    b = c.get(f'{SYS}/Bios', headers=A).json()
    assert b['@Redfish.Settings']['SettingsObject']['@odata.id'] == f'{SYS}/Bios/Pending'
    r = c.patch(f'{SYS}/Bios/Pending', json={'Attributes': {'OperatingModes_ChooseOperatingMode': 'MaximumPerformance'}},
                headers=A)
    assert r.status_code == 200, r.text


def test_imm2_redfish_reduit_et_ui(persona_client, app, serveur_iso):
    sim, c = persona_client('imm2')
    A = auth(*sim.persona.compte)
    assert c.get(SYS, headers=A).status_code == 200
    assert c.get(f'{MGR}/VirtualMedia', headers=A).status_code == 404
    r = c.post('/redfish/v1/SessionService/Sessions', json={'UserName': 'USERID', 'Password': 'PASSW0RD'})
    tok = {'X-Auth-Token': r.headers['X-Auth-Token']}
    r = c.post('/kbmc/ui/api/media', json={'emplacement': '1', 'image': f'{serveur_iso}/test.iso'}, headers=tok)
    assert r.status_code == 200, r.text
    attendre_media(sim)
    assert app.factice.iso
    assert c.post('/kbmc/ui/api/demarrage', json={'cible': 'Cd'}, headers=tok).json()['boot']['target'] == 'Cd'
    assert c.post('/kbmc/ui/api/alimentation', json={'type': 'On'}, headers=tok).status_code == 200


def test_info_ui_par_famille(persona_client):
    for sol, ui in (('ilo6', 'hpe'), ('xcc2', 'lenovo'), ('idrac10', 'dell')):
        sim, c = persona_client(sol)
        i = c.get('/kbmc/ui/info').json()
        assert i['famille'] == ui and i['solution'] == sim.persona.nom


@pytest.mark.parametrize('solution', ['idrac8', 'idrac9', 'idrac10', 'ilo5', 'ilo6', 'ilo7', 'xcc', 'xcc2', 'imm2'])
def test_redfish_tous_les_liens_repondent(persona_client, solution):
    """Parcours de l'arbre Redfish depuis la racine : chaque @odata.id rencontré répond 200 (pas de lien mort)."""
    sim, c = persona_client(solution)
    auth = (sim.cfg.accounts[0].username, sim.persona.compte[1])
    a_voir, vus, morts = ['/redfish/v1'], set(), []

    def liens(d):
        if isinstance(d, dict):
            for k, v in d.items():
                if k == '@odata.id' and isinstance(v, str) and '#' not in v:
                    yield v
                else:
                    yield from liens(v)
        elif isinstance(d, list):
            for x in d:
                yield from liens(x)
    while a_voir and len(vus) < 400:
        u = a_voir.pop()
        cle = u.rstrip('/').lower()
        if cle in vus or 'sessions/' in cle or cle.endswith('/$metadata'):
            continue
        vus.add(cle)
        r = c.get(u, auth=auth)
        if r.status_code != 200:
            morts.append((u, r.status_code))
            continue
        a_voir.extend(liens(r.json()))
    assert not morts, morts
    assert len(vus) > 30


def test_demarrage_unique_garde_pendant_le_post_hpe(persona_client, app, monkeypatch):
    """iLO : BootSourceOverrideEnabled reste « Once » et PostState « InPost » pendant le POST simulé ; un nouveau
    réglage fait pendant le POST n'est pas consommé par la fin de ce POST."""
    from kbmc import engine
    monkeypatch.setattr(engine, 'DELAI_DEMARRAGE_UNIQUE', 0.4)
    sim, c = persona_client('ilo6')
    A = auth(*sim.persona.compte)
    h = app.factice
    r = c.patch(SYS, json={'Boot': {'BootSourceOverrideTarget': 'Cd', 'BootSourceOverrideEnabled': 'Once'}}, headers=A)
    assert r.status_code == 200
    assert c.post(f'{SYS}/Actions/ComputerSystem.Reset', json={'ResetType': 'On'}, headers=A).status_code == 200
    sim._invalider()
    s = c.get(SYS, headers=A).json()
    assert s['Boot']['BootSourceOverrideEnabled'] == 'Once' and s['Boot']['BootSourceOverrideTarget'] == 'Cd'
    assert s['Oem']['Hpe']['PostState'] == 'InPost' and h.ordre == 'cd'
    time.sleep(0.7)
    sim._invalider()
    s = c.get(SYS, headers=A).json()
    assert s['Boot']['BootSourceOverrideEnabled'] == 'Disabled' and s['Oem']['Hpe']['PostState'] == 'FinishedPost'
    assert h.ordre is None
    sim.regler_demarrage('Cd', 'Once')
    sim.reset('ForceRestart')
    sim.regler_demarrage('Pxe', 'Once')       # réglé pendant le POST : gardé pour le démarrage suivant
    time.sleep(0.7)
    assert sim.etat['boot'] == dict(sim.etat['boot'], target='Pxe', enabled='Once') and h.ordre == 'reseau'
