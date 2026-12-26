"""Sauvegarde de l'application kbmc (.kbak) : aller-retour = état identique élément par élément (sur place et vers
une appliance neuve), mauvaise phrase, appli et version incompatibles, droits et ré-authentification de l'API,
réglages (secrets jamais relus, chiffrés), planification et rétention, échec planifié signalé, restauration depuis
l'assistant de premier démarrage."""
import datetime as dt
import hashlib
import json
import os
import sqlite3
import types

import pytest
from fastapi.testclient import TestClient

from kbmc import VERSION, admin, appbackup as ab, crypto, engine, sauvegarde, store

MDP = 'motdepasse-essai-12'
PHRASE = 'phrase de sauvegarde 2026'
STATUT = ('appbackup-derniere', 'appbackup-reussie', 'appbackup-tentative')


def etat_service(**k):
    return types.SimpleNamespace(**{'ip_admin': '127.0.0.1', 'erreurs': [], 'ecoutes': {}, 'reseau_bmc': lambda: None,
                                    **k})


def connecter(app, etat=None, nom='kbmc-admin', mdp=MDP, code=None):
    c = TestClient(admin.creer(app, etat or etat_service()), base_url='https://testserver')
    d = {'username': nom, 'password': mdp}
    if code:
        d['totp'] = code
    r = c.post('/api/v1/auth/login', json=d)
    assert r.status_code == 200, r.text
    c.headers['X-Kbmc'] = r.json()['csrf']
    return c


def peupler(app, adm):
    """État riche : compte local, jeton, BMC avec certificat et clé SSH, média indexé, réglages de sauvegarde."""
    r = adm.post('/api/v1/access/local', json={'utilisateur': 'ops-lecture', 'role': 'reader', 'mot_de_passe': MDP})
    assert r.status_code == 200, r.text
    r = adm.post('/api/v1/access/tokens', json={'name': 'ci', 'role': 'operator'})
    assert r.status_code == 200
    for b in ('srv-01', 'srv-02'):
        app.certificat(b)                                  # certificat autosigné + clé privée dans les secrets
        os.makedirs(os.path.join(app.dossier, 'ssh'), exist_ok=True)
        open(os.path.join(app.dossier, 'ssh', f'{b}.key'), 'w').write(f'clé hôte {b} ' + os.urandom(8).hex())
    tls = os.path.join(app.dossier, 'tls')
    os.makedirs(tls, exist_ok=True)
    cert, cle = crypto.certificat_autosigne('kbmc-essai', '127.0.0.1', ['kbmc-essai'])
    open(os.path.join(tls, 'admin.crt'), 'w').write(cert)
    open(os.path.join(tls, 'admin.key'), 'w').write(cle)
    store.x("INSERT INTO medias(sha256, taille, source, nom, cree, utilise, local, datastores) VALUES(?,?,?,?,?,?,1,?)",
            ('ab' * 32, 1234, 'http://exemple.lan/debian.iso', 'debian.iso', 1.0, 2.0, '["ds1"]'))
    open(app.cache.fichier('ab' * 32), 'wb').write(b'image')       # image présente dans le cache local
    app.bmc('srv-01').journal('lc', 'USR0030', 'Successfully logged in')
    r = adm.put('/api/v1/appbackup/settings', json={
        'actif': False, 'frequence': 'quotidienne', 'heure': '02:00', 'retention': 14,
        'destination': {'type': 'smb', 'hote': 'nas.exemple.lan', 'partage': 'kbak', 'chemin': 'kbmc',
                        'utilisateur': 'kbak'}, 'password': 'mdp-du-partage', 'passphrase': PHRASE})
    assert r.status_code == 200, r.text


def instantane(app) -> dict:
    """État comparable : configuration et secrets, chaque table (sans sessions ni étapes transitoires), fichiers
    d'état (clé maîtresse, TLS, SSH), empreintes des certificats des BMC."""
    db = sqlite3.connect(f'file:{os.path.join(app.dossier, "kbmc.db")}?mode=ro', uri=True)
    tables = {}
    for (t,) in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"):
        if t == 'sessions':
            continue
        lignes = [tuple(r) for r in db.execute(f'SELECT * FROM {t} ORDER BY 1')]    # noqa: S608 — noms de tables lus
        if t == 'kv':
            lignes = [r for r in lignes if r[0] not in STATUT and not r[0].startswith(('setup:', 'enrolement:'))]
        tables[t] = lignes
    db.close()
    fichiers = {}
    for racine, _, noms in os.walk(app.dossier):
        if sauvegarde.LOCAL in racine.split(os.sep) or 'media' in racine.split(os.sep):
            continue
        for n in noms:
            p = os.path.join(racine, n)
            rel = os.path.relpath(p, app.dossier)
            if rel.startswith('kbmc.db'):
                continue
            fichiers[rel] = hashlib.sha256(open(p, 'rb').read()).hexdigest()
    return {'config': app.config.model_dump(mode='json'), 'secrets': app.secrets.model_dump(mode='json'),
            'tables': tables, 'fichiers': fichiers,
            'certificats': {b.id: crypto.infos_certificat(b.certificate.pem)['empreinte_sha256']
                            for b in app.config.bmcs},
            'ip_dediees': {b.id: b.network.address for b in app.config.bmcs}}


def comparer(avant: dict, apres: dict):
    for k in ('config', 'secrets', 'fichiers', 'certificats', 'ip_dediees'):
        assert apres[k] == avant[k], k
    for t, lignes in avant['tables'].items():
        if t == 'audit':      # entrées ajoutées par la restauration elle-même, après la chaîne restaurée
            assert apres['tables'][t][:len(lignes)] == lignes
            assert {r[3] for r in apres['tables'][t][len(lignes):]} <= {'appbackup.restore'}
        else:
            assert apres['tables'][t] == lignes, t


@pytest.fixture
def adm2(app):
    from kbmc import configfile as cf
    cfg, sec = app.copie()
    cfg.admin.password_hash = crypto.hash_password(MDP)
    app.enregistrer(cfg, sec, 'test', 'test.admin')
    etat = etat_service()
    return connecter(app, etat), etat


# ------------------------------------------------------------------------------------------------ aller-retour
def test_aller_retour_sur_place(app, adm2):
    adm, etat = adm2
    peupler(app, adm)
    avant = instantane(app)
    r = adm.post('/api/v1/appbackup/run', json={'send': False})
    assert r.status_code == 200, r.text
    nom = r.json()['fichier']
    assert nom.startswith(f'kbmc-{app.config.system.hostname}-') and nom.endswith(f'-v{VERSION}.kbak')
    h = ab.lire_entete(os.path.join(app.dossier, 'appbackup', nom))
    assert h['app'] == 'kbmc' and h['version'] == VERSION
    # effacement / modification de l'état
    cfg, sec = app.copie()
    cfg.bmcs = cfg.bmcs[:1]
    cfg.bmcs[0].network.address = '192.0.2.99/24'
    sec.hypervisor_passwords['vc1'] = 'autre-mot-de-passe'
    app.enregistrer(cfg, sec, 'test', 'test.modif')
    store.x('DELETE FROM jetons')
    store.x('DELETE FROM medias')
    os.unlink(os.path.join(app.dossier, 'ssh', 'srv-02.key'))
    open(os.path.join(app.dossier, 'tls', 'admin.crt'), 'w').write('autre')
    # aperçu puis restauration (ré-authentification par mot de passe : compte sans TOTP)
    r = adm.post('/api/v1/appbackup/preview', json={'source': 'local', 'name': nom, 'passphrase': PHRASE})
    assert r.status_code == 200, r.text
    chemins = {e['chemin'] for e in r.json()['elements']}
    assert {'kbmc.db', 'master.key', 'tls/admin.crt', 'tls/admin.key', 'ssh/srv-01.key', 'ssh/srv-02.key'} <= chemins
    assert not any(c.startswith(('media/', 'appbackup/', 'maj/')) for c in chemins)
    assert r.json()['extra']['bmcs'] == ['srv-01', 'srv-02']
    r = adm.post('/api/v1/appbackup/restore', json={'source': 'local', 'name': nom, 'passphrase': PHRASE})
    assert r.status_code == 401 and r.json()['key'] == 'auth.reauth'
    r = adm.post('/api/v1/appbackup/restore', json={'source': 'local', 'name': nom, 'passphrase': PHRASE,
                                                     'password': MDP})
    assert r.status_code == 200, r.text
    avant_restau = r.json()['avant']
    assert avant_restau and os.path.exists(os.path.join(app.dossier, 'appbackup', avant_restau))
    comparer(avant, instantane(app))
    assert store.verifier_audit()['ok']
    a = store.q("SELECT * FROM audit WHERE action='appbackup.restore'")[-1]
    assert a['resultat'] == 'ok' and json.loads(a['detail'])['avant'] == avant_restau
    # objets en mémoire rechargés : BMC, mot de passe de l'hyperviseur, secrets de la sauvegarde planifiée
    assert sorted(app.bmcs) == ['srv-01', 'srv-02'] and app.secrets.hypervisor_passwords['vc1'] == 'secret-vc'
    S = etat.sauvegardes
    assert S.secrets() == {'mot_de_passe': 'mdp-du-partage', 'phrase': PHRASE}
    # sessions non restaurées : la session courante est fermée
    assert adm.get('/api/v1/appbackup').status_code == 401


def test_aller_retour_appliance_neuve(app, adm2, tmp_path):
    adm, etat = adm2
    peupler(app, adm)
    avant = instantane(app)
    info = etat.sauvegardes.lancer('test', envoyer=False)
    assert info['ok'], info
    fichier = os.path.join(app.dossier, 'appbackup', info['fichier'])
    neuve = engine.Appliance(str(tmp_path / 'neuve'))         # autre clé maîtresse, base vide
    assert neuve.coffre._cle != app.coffre._cle
    S2 = sauvegarde.Sauvegardes(neuve, etat_service())
    r = S2.restaurer(fichier, PHRASE, 'test')
    assert r['entete']['host'] == app.config.system.hostname and r['bmcs'] == ['srv-01', 'srv-02']
    apres = instantane(neuve)
    # image du cache non sauvegardée (elle est sur le datastore) : l'index reste, marqué non local
    avant['tables']['medias'] = [m[:6] + (0,) + m[7:] for m in avant['tables']['medias']]
    comparer(avant, apres)
    assert open(os.path.join(neuve.dossier, 'master.key'), 'rb').read() == app.coffre._cle


# ------------------------------------------------------------------------------------------------ refus
def test_mauvaise_phrase_et_incompatibles(app, adm2):
    adm, etat = adm2
    peupler(app, adm)
    info = etat.sauvegardes.lancer('test', envoyer=False)
    avant = instantane(app)
    r = adm.post('/api/v1/appbackup/restore', json={'source': 'local', 'name': info['fichier'],
                                                     'passphrase': 'phrase fausse 1234', 'password': MDP})
    assert r.status_code == 400 and r.json()['key'] == 'appbackup.phrase'
    r = adm.post('/api/v1/appbackup/preview', json={'source': 'local', 'name': info['fichier'],
                                                     'passphrase': 'phrase fausse 1234'}, headers={'X-Kbmc-Langue': 'en'})
    assert r.status_code == 400 and r.json()['erreur'] == 'Wrong passphrase, or the file was altered.'
    d = os.path.join(app.dossier, 'appbackup')
    hors = os.path.dirname(app.dossier)
    for appli, version, cle in (('kassette', VERSION, 'appbackup.appli'), ('kbmc', '9.9.9', 'appbackup.version')):
        src = os.path.join(hors, 'src-' + appli)
        os.makedirs(src, exist_ok=True)
        open(os.path.join(src, 'x'), 'w').write('x')
        nom = f'{appli}-autre-20260101-000000-v{version}.kbak'
        ab.creer(os.path.join(d, nom), appli=appli, version=version, hote='autre', phrase=PHRASE, dossier=src)
        r = adm.post('/api/v1/appbackup/restore', json={'source': 'local', 'name': nom, 'passphrase': PHRASE,
                                                         'password': MDP})
        assert r.status_code == 409 and r.json()['key'] == cle, r.text
    # sauvegarde kbmc sans base : refusée avant de toucher à l'état
    src = os.path.join(hors, 'src-vide')
    os.makedirs(src, exist_ok=True)
    open(os.path.join(src, 'autre'), 'w').write('x')
    nom = 'kbmc-autre-20260101-000000-v0.1.0.kbak'
    ab.creer(os.path.join(d, nom), appli='kbmc', version='0.1.0', hote='autre', phrase=PHRASE, dossier=src)
    r = adm.post('/api/v1/appbackup/restore', json={'source': 'local', 'name': nom, 'passphrase': PHRASE,
                                                     'password': MDP})
    assert r.status_code == 400 and r.json()['key'] == 'appbackup.integrite'
    r = adm.post('/api/v1/appbackup/restore', json={'source': 'local', 'name': '../kbmc.db', 'passphrase': PHRASE,
                                                     'password': MDP})
    assert r.status_code == 400 and r.json()['key'] == 'appbackup.nom'
    comparer(avant, instantane(app))


# ------------------------------------------------------------------------------------------------ API : droits
def test_droits_et_reauth_totp(app, adm2):
    adm, etat = adm2
    peupler(app, adm)
    lec = connecter(app, etat, 'ops-lecture')
    assert lec.get('/api/v1/appbackup').status_code == 403
    assert lec.post('/api/v1/appbackup/run', json={}).status_code == 403
    jeton = adm.post('/api/v1/access/tokens', json={'name': 'op', 'role': 'operator'}).json()['valeur']
    c = TestClient(admin.creer(app, etat), base_url='https://testserver')
    assert c.get('/api/v1/appbackup', headers={'Authorization': f'Bearer {jeton}'}).status_code == 403
    info = etat.sauvegardes.lancer('test', envoyer=False)
    actions = [x['action'] for x in store.q('SELECT action FROM audit')]
    assert 'appbackup.run' in actions and 'appbackup.settings' in actions
    # compte avec double authentification : code TOTP exigé, le mot de passe seul ne suffit pas
    cfg, sec = app.copie()
    sec.admin_totp = crypto.totp_secret()
    app.enregistrer(cfg, sec, 'test', 'test.totp')
    t = connecter(app, etat, code=crypto.totp_code(sec.admin_totp))
    d = {'source': 'local', 'name': info['fichier'], 'passphrase': PHRASE}
    r = t.post('/api/v1/appbackup/restore', json={**d, 'password': MDP})
    assert r.status_code == 401 and r.json()['key'] == 'auth.reauth'
    r = t.post('/api/v1/appbackup/restore', json={**d, 'code': crypto.totp_code(sec.admin_totp)})
    assert r.status_code == 200, r.text
    assert store.q('SELECT action FROM audit ORDER BY id DESC LIMIT 1')[0]['action'] == 'appbackup.restore'


def test_telechargement_depot_suppression(app, adm2):
    adm, etat = adm2
    peupler(app, adm)
    nom = adm.post('/api/v1/appbackup/run', json={'send': False}).json()['fichier']
    r = adm.get(f'/api/v1/appbackup/files/{nom}')
    assert r.status_code == 200 and r.content.startswith(ab.MAGIC)
    contenu = r.content
    assert adm.delete(f'/api/v1/appbackup/files/{nom}').status_code == 200
    assert adm.get(f'/api/v1/appbackup/files/{nom}').status_code == 404
    r = adm.post('/api/v1/appbackup/upload', content=contenu, headers={'X-Kbmc-Fichier': nom})
    assert r.status_code == 200 and r.json()['app'] == 'kbmc', r.text
    l = adm.get('/api/v1/appbackup').json()['local']
    assert [(e['nom'], e['origine']) for e in l] == [(nom, 'recu')]
    r = adm.post('/api/v1/appbackup/upload', content=b'pas une sauvegarde', headers={'X-Kbmc-Fichier': 'x.kbak'})
    assert r.status_code == 400 and r.json()['key'] == 'appbackup.magic'
    assert not os.path.exists(os.path.join(app.dossier, 'appbackup', 'recus', 'x.kbak'))


# ------------------------------------------------------------------------------------------------ réglages
def test_reglages_secrets(app, adm2):
    adm, etat = adm2
    r = adm.put('/api/v1/appbackup/settings', json={'actif': True, 'heure': '02:00', 'destination': {
        'type': 'nfs', 'hote': '192.0.2.10', 'export': '/srv/kbak/nfs', 'chemin': 'kbmc'}})
    assert r.status_code == 400 and r.json()['key'] == 'appbackup.phrase_courte'         # planifiée sans phrase
    r = adm.put('/api/v1/appbackup/settings', json={'actif': True, 'heure': '25:00', 'passphrase': PHRASE,
                                                     'destination': {'type': 'nfs', 'hote': '192.0.2.10',
                                                                     'export': '/srv/kbak/nfs'}})
    assert r.status_code == 400 and r.json()['key'] == 'appbackup.champ'
    r = adm.put('/api/v1/appbackup/settings', json={'actif': True, 'heure': '03:15', 'retention': 3,
                                                     'passphrase': PHRASE, 'password': 'secret-nas',
                                                     'destination': {'type': 'sftp', 'hote': '192.0.2.10', 'port': 22,
                                                                     'utilisateur': 'kbak', 'chemin': 'sftp/kbmc'}})
    assert r.status_code == 200, r.text
    v = adm.get('/api/v1/appbackup/settings').json()
    assert v['mot_de_passe_defini'] and v['phrase_definie'] and v['heure'] == '03:15' and v['retention'] == 3
    texte = json.dumps(adm.get('/api/v1/appbackup').json())
    assert PHRASE not in texte and 'secret-nas' not in texte
    brut = json.dumps(store.q('SELECT * FROM kv'))
    assert PHRASE not in brut and 'secret-nas' not in brut                      # chiffrés par la clé maîtresse
    # réglages enregistrés sans les secrets : secrets gardés
    r = adm.put('/api/v1/appbackup/settings', json={**{k: v[k] for k in ('actif', 'frequence', 'heure', 'jour',
                                                                          'retention', 'destination')}})
    assert r.status_code == 200 and etat.sauvegardes.secrets()['mot_de_passe'] == 'secret-nas'
    assert adm.get('/api/etat').json()['sauvegarde']['prochaine'] is not None


# ------------------------------------------------------------------------------------------------ planification
class DossierDest(ab.Destination):
    """Destination factice : un dossier local (mêmes méthodes que SMB / NFS / SFTP)."""
    racine = None
    panne = False

    def _impl(self):
        d = os.path.join(self.racine, self.r['chemin'])
        os.makedirs(d, exist_ok=True)
        moi = self

        class I:
            def envoyer(self, local, nom):
                if moi.panne:
                    raise ab.ErreurSauvegarde('destination', detail='NT_STATUS_ACCESS_DENIED')
                open(os.path.join(d, nom), 'wb').write(open(local, 'rb').read())

            def lister(self):
                return [{'nom': n, 'taille': os.path.getsize(os.path.join(d, n))} for n in os.listdir(d)
                        if n.endswith('.kbak')]

            def recuperer(self, nom, local):
                open(local, 'wb').write(open(os.path.join(d, nom), 'rb').read())

            def supprimer(self, nom):
                os.unlink(os.path.join(d, nom))
        return I()


def test_planification_retention_et_echec(app, adm2, tmp_path, monkeypatch):
    adm, etat = adm2
    erreurs = []
    etat.erreur = lambda quoi, msg: erreurs.append((quoi, msg))
    DossierDest.racine = str(tmp_path / 'nas')
    monkeypatch.setattr(ab, 'Destination', DossierDest)
    monkeypatch.setattr(sauvegarde.ab, 'Destination', DossierDest)
    S = etat.sauvegardes
    r = adm.put('/api/v1/appbackup/settings', json={'actif': True, 'heure': '02:00', 'retention': 2,
                                                     'passphrase': PHRASE, 'password': 'x',
                                                     'destination': {'type': 'smb', 'hote': 'nas.exemple.lan',
                                                                     'partage': 'kbak', 'chemin': 'kbmc'}})
    assert r.status_code == 200, r.text
    assert adm.post('/api/v1/appbackup/test', json={}).json()['ok']
    zone = dt.datetime.now().astimezone().tzinfo
    horloge = [dt.datetime(2026, 12, 20, 1, 0, tzinfo=zone)]
    monkeypatch.setattr(ab, '_maintenant', lambda: horloge[0])
    store.kv_set(sauvegarde.CLE_TENTATIVE, horloge[0].timestamp())
    assert S.tick(horloge[0]) is None                                   # avant 02:00 : rien
    for jour in (20, 21, 22):
        horloge[0] = dt.datetime(2026, 12, jour, 2, 0, 30, tzinfo=zone)
        res = S.tick(horloge[0])
        assert res and res['ok'] and res['planifiee'], res
        assert S.tick(horloge[0]) is None                               # une seule fois par échéance
    noms = sorted(os.listdir(tmp_path / 'nas' / 'kbmc'))
    assert len(noms) == 2 and noms[0].startswith(f'kbmc-{app.config.system.hostname}-20261221-0200')
    assert res['supprimes'] and res['supprimes'][0].startswith(f'kbmc-{app.config.system.hostname}-20261220')
    l = adm.get('/api/v1/appbackup/remote').json()['files']
    assert [e['nom'] for e in l] == noms
    # arrêt de 3 jours : une seule sauvegarde au redémarrage, pas de rattrapage multiple
    horloge[0] = dt.datetime(2026, 12, 25, 9, 0, tzinfo=zone)
    assert S.tick(horloge[0]) and S.tick(horloge[0]) is None
    # échec planifié : résultat gardé, erreur du service (alerte e-mail / syslog), audit en échec
    DossierDest.panne = True
    horloge[0] = dt.datetime(2026, 12, 26, 2, 1, tzinfo=zone)
    res = S.tick(horloge[0])
    DossierDest.panne = False
    assert res and not res['ok'] and 'NT_STATUS_ACCESS_DENIED' in res['erreur']
    assert erreurs and erreurs[-1][0] == 'sauvegarde'
    e = adm.get('/api/etat').json()['sauvegarde']
    assert e['derniere']['ok'] is False and e['reussie']['ok'] is True
    assert store.q("SELECT resultat FROM audit WHERE action='appbackup.run' ORDER BY id DESC LIMIT 1")[0]['resultat'] \
        == 'echec'
    # restauration depuis la destination
    r = adm.post('/api/v1/appbackup/restore', json={'source': 'remote', 'name': noms[-1], 'passphrase': PHRASE,
                                                     'password': MDP})
    assert r.status_code == 200, r.text
    assert len(os.listdir(os.path.join(app.dossier, 'appbackup'))) <= sauvegarde.GARDER_LOCAL + 1   # + recus/


# ------------------------------------------------------------------------------------------------ assistant
def test_restauration_depuis_assistant(app, adm2, tmp_path):
    adm, etat = adm2
    peupler(app, adm)
    avant = instantane(app)
    info = etat.sauvegardes.lancer('test', envoyer=False)
    contenu = open(os.path.join(app.dossier, 'appbackup', info['fichier']), 'rb').read()
    neuve = engine.Appliance(str(tmp_path / 'neuve'))              # appliance neuve, sans compte (enrôlement)
    from kbmc import acces
    code = acces.code_enrolement(neuve.dossier)
    c = TestClient(admin.creer(neuve, etat_service()), base_url='https://testserver')
    r = c.post('/api/v1/setup/restore/upload', content=contenu, headers={'X-Kbmc-Fichier': info['fichier']})
    assert r.status_code == 400                                        # sans jeton d'enrôlement : refus
    j = c.post('/api/v1/setup/start', json={'code': code}).json()['session']
    r = c.post('/api/v1/setup/restore/upload', content=contenu,
               headers={'X-Kbmc-Fichier': info['fichier'], 'X-Kbmc-Setup': j})
    assert r.status_code == 200, r.text
    d = {'session': j, 'source': 'local', 'name': info['fichier'], 'passphrase': PHRASE}
    r = c.post('/api/v1/setup/restore', json={**d, 'preview': True})
    assert r.status_code == 200 and r.json()['entete']['host'] == app.config.system.hostname
    r = c.post('/api/v1/setup/restore', json=d)
    assert r.status_code == 200, r.text
    assert r.json()['admin'] == 'kbmc-admin'
    avant['tables']['medias'] = [m[:6] + (0,) + m[7:] for m in avant['tables']['medias']]
    comparer(avant, instantane(neuve))
    assert not os.path.exists(os.path.join(neuve.dossier, 'enroll-code'))
    assert c.get('/api/v1/auth/methods').json()['installation'] is False
    connecter(neuve)                                                   # compte restauré utilisable
    # assistant terminé : l'étape n'est plus ouverte
    assert c.post('/api/v1/setup/restore', json=d).status_code in (400, 401)
