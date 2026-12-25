"""Cache de médias : récupère une image (HTTP, HTTPS, NFS, CIFS / SMB), la range par empreinte SHA-256 et la rend
disponible sur le datastore de l'hyperviseur, une seule fois par empreinte et par datastore.

Formats de chemin acceptés (comme une BMC) :
- http://serveur/chemin/image.iso, https://… (certificat du serveur d'images non vérifié, comme une BMC) ;
- NFS : serveur:/export/chemin/image.iso ou nfs://serveur/export/chemin/image.iso (outil nfs-cp de libnfs) ;
- CIFS : //serveur/partage/chemin/image.iso, \\\\serveur\\partage\\…, ou cifs://… / smb://… (outil smbclient),
  avec nom d'utilisateur, mot de passe et domaine facultatifs.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import ssl
import subprocess
import tempfile
import threading
import time
import urllib.parse
import urllib.request

from . import store

MAX_TAILLE = 64 << 30          # 64 Gio
EXTENSIONS = ('.iso', '.img')


class ErreurMedia(Exception):
    def __init__(self, message: str, code: str = 'RAC0720'):
        super().__init__(message)
        self.code = code


def analyser(chemin: str) -> dict:
    """Décompose un chemin d'image : {protocole: HTTP|HTTPS|NFS|CIFS, hote, chemin, nom}."""
    c = (chemin or '').strip()
    if not c or len(c) > 2048 or any(ord(x) < 32 for x in c):
        raise ErreurMedia('chemin d\'image vide ou invalide', 'RAC0720')
    m = re.match(r'^(https?)://([^/\s]+)(/\S*)$', c, re.I)
    if m:
        return {'protocole': m.group(1).upper(), 'hote': m.group(2), 'chemin': m.group(3), 'url': c,
                'nom': urllib.parse.unquote(m.group(3).rsplit('/', 1)[-1])}
    m = re.match(r'^nfs://([^/\s]+)(/\S+)$', c, re.I) or re.match(r'^([A-Za-z0-9.\-\[\]:]+?):(/\S+)$', c)
    if m:
        return {'protocole': 'NFS', 'hote': m.group(1), 'chemin': m.group(2),
                'url': f'nfs://{m.group(1)}{m.group(2)}', 'nom': m.group(2).rsplit('/', 1)[-1]}
    c2 = c.replace('\\', '/')
    m = re.match(r'^(?:(?:cifs|smb)://|//)([^/\s]+)/([^/]+)/(.+)$', c2, re.I)
    if m:
        return {'protocole': 'CIFS', 'hote': m.group(1), 'partage': m.group(2), 'chemin': m.group(3),
                'url': f'//{m.group(1)}/{m.group(2)}/{m.group(3)}', 'nom': m.group(3).rsplit('/', 1)[-1]}
    raise ErreurMedia(f'chemin d\'image non reconnu : {c} (http(s)://…, serveur:/chemin ou //serveur/partage/…)',
                      'RAC0720')


class Cache:
    def __init__(self, dossier: str):
        self.dossier = dossier
        os.makedirs(dossier, exist_ok=True)
        self._verrous: dict[str, threading.Lock] = {}
        self._v = threading.Lock()

    def _verrou(self, cle: str) -> threading.Lock:
        with self._v:
            return self._verrous.setdefault(cle, threading.Lock())

    def fichier(self, sha: str) -> str:
        return os.path.join(self.dossier, sha + '.img')

    # ---------------------------------------------------------------- récupération
    def recuperer(self, chemin: str, utilisateur: str = '', mdp: str = '', domaine: str = '',
                  progression=None) -> dict:
        """Récupère l'image (ou la retrouve dans le cache) ; rend la ligne du cache."""
        a = analyser(chemin)
        if not a['nom'].lower().endswith(EXTENSIONS):
            raise ErreurMedia(f'{a["nom"]} : image .iso ou .img attendue', 'RAC0720')
        with self._verrou(a['url']):
            connu = store.q('SELECT * FROM medias WHERE source=? AND local=1 ORDER BY utilise DESC', (a['url'],))
            for m in connu:
                if os.path.exists(self.fichier(m['sha256'])) and self._identique(a, m, utilisateur, mdp, domaine):
                    store.x('UPDATE medias SET utilise=? WHERE sha256=?', (time.time(), m['sha256']))
                    return m
            fd, tmp = tempfile.mkstemp(prefix='dl-', dir=self.dossier)
            os.close(fd)
            try:
                if a['protocole'] in ('HTTP', 'HTTPS'):
                    self._http(a['url'], tmp, utilisateur, mdp, progression)
                elif a['protocole'] == 'NFS':
                    self._nfs(a, tmp)
                else:
                    self._cifs(a, tmp, utilisateur, mdp, domaine)
                taille = os.path.getsize(tmp)
                if taille == 0:
                    raise ErreurMedia('image vide', 'RAC0720')
                sha = _sha256(tmp)
                dest = self.fichier(sha)
                if os.path.exists(dest):
                    os.unlink(tmp)
                else:
                    os.chmod(tmp, 0o640)
                    os.replace(tmp, dest)
            except BaseException:
                if os.path.exists(tmp):
                    os.unlink(tmp)
                raise
            t = time.time()
            store.x('INSERT INTO medias(sha256, taille, source, nom, cree, utilise, local) VALUES(?,?,?,?,?,?,1) '
                    'ON CONFLICT(sha256) DO UPDATE SET source=excluded.source, nom=excluded.nom, utilise=excluded.utilise, '
                    'local=1', (sha, taille, a['url'], a['nom'], t, t))
            return store.q('SELECT * FROM medias WHERE sha256=?', (sha,))[0]

    def _identique(self, a: dict, m: dict, utilisateur: str, mdp: str, domaine: str) -> bool:
        """Image déjà en cache encore à jour : même taille à la source (HTTP : en-tête Content-Length)."""
        if a['protocole'] not in ('HTTP', 'HTTPS'):
            return True
        try:
            req = urllib.request.Request(a['url'], method='HEAD', headers=_entetes(utilisateur, mdp))
            with urllib.request.urlopen(req, context=_ctx(), timeout=20) as r:
                n = r.headers.get('Content-Length')
            return n is None or int(n) == m['taille']
        except OSError:
            return True              # source injoignable : la copie en cache fait foi

    def _http(self, url: str, dest: str, utilisateur: str, mdp: str, progression):
        req = urllib.request.Request(url, headers=_entetes(utilisateur, mdp))
        try:
            r = urllib.request.urlopen(req, context=_ctx(), timeout=60)
        except urllib.error.HTTPError as e:
            raise ErreurMedia(f'{url} : HTTP {e.code}', 'RAC0720') from None
        except OSError as e:
            raise ErreurMedia(f'{url} injoignable : {e}', 'RAC0720') from None
        with r, open(dest, 'wb') as f:
            total = int(r.headers.get('Content-Length') or 0)
            if total > MAX_TAILLE:
                raise ErreurMedia('image trop grosse (64 Gio au plus)', 'RAC0720')
            lu = 0
            while True:
                b = r.read(1 << 20)
                if not b:
                    break
                f.write(b)
                lu += len(b)
                if lu > MAX_TAILLE:
                    raise ErreurMedia('image trop grosse (64 Gio au plus)', 'RAC0720')
                if progression:
                    progression('telechargement', lu, total)
            if total and lu != total:
                raise ErreurMedia(f'{url} : téléchargement incomplet ({lu}/{total} octets)', 'RAC0720')

    def _nfs(self, a: dict, dest: str):
        outil = shutil.which('nfs-cp')
        if not outil:
            raise ErreurMedia('outil nfs-cp (libnfs-utils) absent', 'RAC0720')
        r = subprocess.run([outil, a['url'], dest], capture_output=True, text=True, timeout=7200)
        if r.returncode != 0:
            raise ErreurMedia(f'NFS {a["url"]} : {(r.stderr or r.stdout).strip()[:300]}', 'RAC0720')

    def _cifs(self, a: dict, dest: str, utilisateur: str, mdp: str, domaine: str):
        outil = shutil.which('smbclient')
        if not outil:
            raise ErreurMedia('outil smbclient absent', 'RAC0720')
        env = dict(os.environ)
        auth = tempfile.NamedTemporaryFile('w', prefix='smb-', delete=False)
        try:
            os.chmod(auth.name, 0o600)
            auth.write(f'username = {utilisateur or "guest"}\npassword = {mdp}\n')
            if domaine:
                auth.write(f'domain = {domaine}\n')
            auth.close()
            dossier, _, fichier = a['chemin'].replace('/', '\\').rpartition('\\')
            cmd = f'{"cd " + _q(dossier) + "; " if dossier else ""}get {_q(fichier)} {_q(dest)}'
            r = subprocess.run([outil, f'//{a["hote"]}/{a["partage"]}', '-A', auth.name, '-c', cmd],
                               capture_output=True, text=True, timeout=7200, env=env)
        finally:
            os.unlink(auth.name)
        if r.returncode != 0 or not os.path.getsize(dest):
            raise ErreurMedia(f'CIFS {a["url"]} : {(r.stdout + r.stderr).strip()[-300:]}', 'RAC0720')

    def ajouter_fichier(self, source: str, nom: str) -> dict:
        """Image téléversée depuis le poste (console virtuelle) : déplacée dans le cache."""
        sha = _sha256(source)
        dest = self.fichier(sha)
        if os.path.exists(dest):
            os.unlink(source)
        else:
            os.chmod(source, 0o640)
            os.replace(source, dest)
        t = time.time()
        store.x('INSERT INTO medias(sha256, taille, source, nom, cree, utilise, local) VALUES(?,?,?,?,?,?,1) '
                'ON CONFLICT(sha256) DO UPDATE SET utilise=excluded.utilise, local=1',
                (sha, os.path.getsize(dest), 'upload:' + nom, nom, t, t))
        return store.q('SELECT * FROM medias WHERE sha256=?', (sha,))[0]

    # ---------------------------------------------------------------- datastore
    def sur_datastore(self, m: dict, hyp, nom_vm: str, datastore: str, dossier: str, progression=None) -> str:
        """Chemin « [datastore] dossier/<sha>.iso » de l'image, déposée si absente (une fois par empreinte)."""
        rel = f'{dossier}/{m["sha256"]}.iso'
        with self._verrou('ds:' + datastore + rel):
            if hyp.fichier_existe(nom_vm, datastore, rel) != m['taille']:
                src = self.fichier(m['sha256'])
                if not os.path.exists(src):
                    raise ErreurMedia('image absente du cache local', 'RAC0720')
                hyp.deposer(nom_vm, datastore, rel, src,
                            (lambda lu, tot: progression('depot', lu, tot)) if progression else None)
            ds = set(json.loads(store.q('SELECT datastores FROM medias WHERE sha256=?', (m['sha256'],))[0]['datastores']))
            ds.add(datastore)
            store.x('UPDATE medias SET datastores=?, utilise=? WHERE sha256=?', (json.dumps(sorted(ds)), time.time(),
                                                                                m['sha256']))
        return f'[{datastore}] {rel}'

    def lister(self) -> list[dict]:
        r = store.q('SELECT * FROM medias ORDER BY utilise DESC')
        for m in r:
            m['datastores'] = json.loads(m['datastores'])
            m['present'] = os.path.exists(self.fichier(m['sha256']))
        return r

    def purger(self, sha: str) -> None:
        f = self.fichier(sha)
        if os.path.exists(f):
            os.unlink(f)
        store.x('UPDATE medias SET local=0 WHERE sha256=?', (sha,))

    def occupation(self) -> dict:
        st = os.statvfs(self.dossier)
        utilise = sum(os.path.getsize(os.path.join(self.dossier, f)) for f in os.listdir(self.dossier)
                      if f.endswith('.img'))
        return {'utilise': utilise, 'libre': st.f_bavail * st.f_frsize, 'total': st.f_blocks * st.f_frsize}


def _q(s: str) -> str:
    return '"' + s.replace('"', '') + '"'


def _ctx() -> ssl.SSLContext:
    c = ssl.create_default_context()
    c.check_hostname = False
    c.verify_mode = ssl.CERT_NONE        # comme une BMC : certificat du serveur d'images non vérifié
    return c


def _entetes(utilisateur: str, mdp: str) -> dict:
    h = {'User-Agent': 'kbmc-virtual-media'}
    if utilisateur:
        import base64
        h['Authorization'] = 'Basic ' + base64.b64encode(f'{utilisateur}:{mdp}'.encode()).decode()
    return h


def _sha256(chemin: str) -> str:
    h = hashlib.sha256()
    with open(chemin, 'rb') as f:
        for b in iter(lambda: f.read(4 << 20), b''):
            h.update(b)
    return h.hexdigest()
