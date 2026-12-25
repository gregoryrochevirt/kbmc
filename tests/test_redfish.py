import base64
import time

AUTH = {'Authorization': 'Basic ' + base64.b64encode(b'root:calvin').decode()}
SYS = '/redfish/v1/Systems/System.Embedded.1'
MGR = '/redfish/v1/Managers/iDRAC.Embedded.1'


def attendre_media(sim, delai=10):
    t = time.time()
    while sim.media('1')['etat'] not in ('connecte', 'deconnecte') and time.time() - t < delai:
        time.sleep(0.05)


def test_racine_sans_auth(client):
    r = client.get('/redfish/v1')
    assert r.status_code == 200
    assert r.json()['Vendor'] == 'Dell' and r.json()['Oem']['Dell']['ServiceTag'] == '7KX4Q2B'
    assert client.get(SYS).status_code == 401


def test_session_x_auth_token(client):
    r = client.post('/redfish/v1/SessionService/Sessions', json={'UserName': 'root', 'Password': 'calvin'})
    assert r.status_code == 201
    j = r.headers['X-Auth-Token']
    r2 = client.get(SYS, headers={'X-Auth-Token': j})
    assert r2.status_code == 200 and r2.json()['Model'] == 'PowerEdge R650'
    assert client.delete(r.headers['Location'], headers={'X-Auth-Token': j}).status_code == 200
    assert client.get(SYS, headers={'X-Auth-Token': j}).status_code == 401


def test_mauvais_mot_de_passe(client):
    r = client.post('/redfish/v1/SessionService/Sessions', json={'UserName': 'root', 'Password': 'faux'})
    assert r.status_code == 401


def test_parcours_installation(client, app, sim, serveur_iso):
    h = app.factice
    r = client.post(f'{SYS}/VirtualMedia/1/Actions/VirtualMedia.InsertMedia',
                    json={'Image': f'{serveur_iso}/test.iso', 'Inserted': True, 'WriteProtected': True},
                    headers=AUTH)
    assert r.status_code == 204, r.text
    attendre_media(sim)
    assert h.iso and h.iso.startswith('[datastore1] kbmc-media/')
    v = client.get(f'{SYS}/VirtualMedia/1', headers=AUTH).json()
    assert v['Inserted'] is True and v['Image'].endswith('test.iso')
    r = client.patch(SYS, json={'Boot': {'BootSourceOverrideTarget': 'Cd', 'BootSourceOverrideEnabled': 'Once'}},
                     headers=AUTH)
    assert r.status_code == 200
    assert h.ordre == 'cd'
    b = client.get(SYS, headers=AUTH).json()['Boot']
    assert b['BootSourceOverrideTarget'] == 'Cd' and b['BootSourceOverrideEnabled'] == 'Once'
    assert client.post(f'{SYS}/Actions/ComputerSystem.Reset', json={'ResetType': 'On'}, headers=AUTH).status_code == 204
    assert h.on and h.gestes[-1].startswith('allumer ordre=cd iso=[datastore1]')
    assert h.ordre == 'cd'             # gardé pendant le POST de la VM
    b = client.get(SYS, headers=AUTH).json()['Boot']
    assert b['BootSourceOverrideEnabled'] == 'Once' and b['BootSourceOverrideTarget'] == 'Cd'   # comme une vraie BMC
    assert client.get(f'{MGR}/Attributes', headers=AUTH).json()['Attributes']['ServerBoot.1.BootOnce'] == 'Enabled'
    time.sleep(0.5)
    assert h.ordre is None             # démarrage unique consommé
    b = client.get(SYS, headers=AUTH).json()['Boot']
    assert b['BootSourceOverrideEnabled'] == 'Disabled' and b['BootSourceOverrideTarget'] == 'None'
    sim._invalider()
    assert client.post(f'{SYS}/Actions/ComputerSystem.Reset', json={'ResetType': 'On'},
                       headers=AUTH).status_code == 409
    assert client.post(f'{SYS}/VirtualMedia/1/Actions/VirtualMedia.EjectMedia', json={},
                       headers=AUTH).status_code == 204
    assert h.iso is None
    lc = client.get(f'{MGR}/LogServices/Lclog/Entries', headers=AUTH).json()
    assert any('connected' in e['Message'] for e in lc['Members'])


def test_licence_basic_refuse_media(client, app, sim):
    cfg, sec = app.copie()
    cfg.bmcs[0].license = 'basic'
    app.enregistrer(cfg, sec, 'test', 'licence')
    r = client.post(f'{SYS}/VirtualMedia/1/Actions/VirtualMedia.InsertMedia', json={'Image': 'http://x/y.iso'},
                    headers=AUTH)
    assert r.status_code == 400
    assert 'LIC501' in r.json()['error']['@Message.ExtendedInfo'][0]['MessageId']


def test_bios_en_attente_et_job(client, app, sim):
    r = client.patch(f'{SYS}/Bios/Settings', json={'Attributes': {'ProcVirtualization': 'Disabled'}}, headers=AUTH)
    assert r.status_code == 200
    assert client.get(f'{SYS}/Bios/Settings', headers=AUTH).json()['Attributes'] == {'ProcVirtualization': 'Disabled'}
    r = client.post(f'{MGR}/Jobs', json={'TargetSettingsURI': f'{SYS}/Bios/Settings'}, headers=AUTH)
    assert r.status_code == 200 and '/Jobs/JID_' in r.headers['Location']
    client.post(f'{SYS}/Actions/ComputerSystem.Reset', json={'ResetType': 'On'}, headers=AUTH)
    a = client.get(f'{SYS}/Bios', headers=AUTH).json()['Attributes']
    assert a['ProcVirtualization'] == 'Disabled'
    j = client.get(r.headers['Location'], headers=AUTH).json()
    assert j['JobState'] == 'Completed'


def test_attributs_idrac_firstbootdevice(client, app):
    r = client.patch(f'{MGR}/Attributes', json={'Attributes': {'ServerBoot.1.BootOnce': 'Enabled',
                                                               'ServerBoot.1.FirstBootDevice': 'VCD-DVD'}},
                     headers=AUTH)
    assert r.status_code == 200, r.text
    assert app.factice.ordre == 'cd'
    a = client.get(f'{MGR}/Attributes', headers=AUTH).json()['Attributes']
    assert a['ServerBoot.1.BootOnce'] == 'Enabled' and a['ServerBoot.1.FirstBootDevice'] == 'VCD-DVD'


def test_lecture_seule_refuse_actions(client):
    h = {'Authorization': 'Basic ' + base64.b64encode(b'lecture:lecture1').decode()}
    assert client.get(SYS, headers=h).status_code == 200
    assert client.post(f'{SYS}/Actions/ComputerSystem.Reset', json={'ResetType': 'On'}, headers=h).status_code == 403


def test_non_implemente_journalise(client):
    from kbmc import store
    r = client.get('/redfish/v1/Systems/System.Embedded.1/Inexistant', headers=AUTH)
    assert r.status_code == 404
    lignes = store.q('SELECT * FROM requetes WHERE implemente=0')
    assert any('Inexistant' in x['chemin'] for x in lignes)


def test_export_scp(client):
    r = client.post(f'{MGR}/Actions/Oem/EID_674_Manager.ExportSystemConfiguration',
                    json={'ExportFormat': 'XML', 'ShareParameters': {'Target': 'ALL'}}, headers=AUTH)
    assert r.status_code == 202
    x = client.get(r.headers['Location'], headers=AUTH)
    assert x.status_code == 200 and '<SystemConfiguration' in x.text


def test_toutes_les_ressources_liees(client):
    """Parcours des @odata.id depuis la racine : aucune ressource annoncée ne doit être absente."""
    vu, file, absents = set(), ['/redfish/v1'], []

    def liens(o):
        if isinstance(o, dict):
            for k, v in o.items():
                if k == '@odata.id' and isinstance(v, str) and '#' not in v:
                    yield v
                else:
                    yield from liens(v)
        elif isinstance(o, list):
            for x in o:
                yield from liens(x)
    while file:
        p = file.pop()
        if p in vu:
            continue
        vu.add(p)
        r = client.get(p, headers=AUTH)
        if r.status_code != 200:
            absents.append((p, r.status_code))
            continue
        if r.headers['content-type'].startswith('application/json'):
            file.extend(x for x in liens(r.json()) if x not in vu)
    assert not absents, "\n".join(f"{p} {c}" for p, c in absents)
    assert len(vu) > 60


def test_expand_select_et_oem_dell(client):
    """Paramètres $expand / $select et ressources OEM lues par dellemc.openmanage.idrac_system_info."""
    a = ('root', 'calvin')
    r = client.get('/redfish/v1/Chassis/System.Embedded.1?$select=PhysicalSecurity/IntrusionSensor', auth=a).json()
    assert r['PhysicalSecurity'] == {'IntrusionSensor': 'Normal'} and 'Model' not in r
    r = client.get('/redfish/v1/Systems/System.Embedded.1/Processors?$expand=*($levels=1)', auth=a).json()
    assert r['Members'] and all('ProcessorType' in m for m in r['Members'])
    r = client.get('/redfish/v1/Managers/iDRAC.Embedded.1/Oem/Dell/DellAttributes/iDRAC.Embedded.1', auth=a).json()
    assert r['Attributes']['Lockdown.1.SystemLockdown'] == 'Disabled'
    assert not any('Password' in k for k in r['Attributes'])
    r = client.get('/redfish/v1/Systems/System.Embedded.1/Oem/Dell/DellSystem/System.Embedded.1', auth=a).json()
    assert r['smbiosGUID'] and r['NodeID']
    r = client.get('/redfish/v1/Chassis/System.Embedded.1/Sensors/System%20Board%20Fan1A', auth=a).json()
    assert r['ReadingUnits'] == 'RPM'
    r = client.patch('/redfish/v1/Managers/System.Embedded.1/Attributes', auth=a,
                     json={'Attributes': {'ServerOS.1.HostName': 'x'}})
    assert r.status_code == 400 and 'PropertyNotWritable' in r.text
