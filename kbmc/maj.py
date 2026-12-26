"""Mises à jour du code de kbmc : vérification d'une source, téléchargement, contrôle, installation par root.

Livrable d'une version : archive « kbmc-<version>.tar.gz » (même contenu que l'archive du code source servie par
l'appliance : kbmc/, appliance/, docs/, tools/, tests/, LICENSE, README.md, CHANGELOG.md) et « SHA256SUMS ».
Sources : releases GitHub (gregoryrochevirt/kbmc), releases GitLab (API v4 du projet, jeton facultatif), serveur HTTP
(dossier contenant latest.json, l'archive et SHA256SUMS), fichier déposé dans l'interface.
L'installation remplace /opt/kbmc (copie précédente gardée dans /opt/kbmc.prev) puis relance le service ; les paquets
Debian ne changent pas (nouvelle OVA quand les notes de version le demandent).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import tarfile
import urllib.error
import urllib.request

GITHUB = 'https://api.github.com/repos/gregoryrochevirt/kbmc/releases/latest'
VERSION_RE = r'^[0-9]+\.[0-9]+\.[0-9]+$'
INCLUS = ('kbmc', 'LICENSE', 'README.md', 'CHANGELOG.md', 'appliance', 'docs', 'tools', 'tests')


class ErreurMaj(Exception):
    pass


def cle_version(v: str) -> tuple:
    return tuple(int(x) for x in v.split('.')) if re.fullmatch(VERSION_RE, v or '') else (0,)


def _get(url: str, entetes: dict | None = None, limite: int = 512 << 20) -> bytes:
    req = urllib.request.Request(url, headers={'User-Agent': 'kbmc', **(entetes or {})})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:          # noqa: S310 — source choisie par l'admin
            d = r.read(limite + 1)
    except urllib.error.HTTPError as e:
        raise ErreurMaj(f'{url} : HTTP {e.code}') from None
    except OSError as e:
        raise ErreurMaj(f'serveur injoignable : {e}') from None
    if len(d) > limite:
        raise ErreurMaj('fichier trop gros')
    return d


def verifier_source(cfg, jeton: str | None) -> dict:
    """→ {version, notes, archive (URL), sommes (URL)} de la dernière version publiée par la source."""
    u = cfg.updates
    if u.source == 'github':
        r = json.loads(_get(GITHUB, {'Accept': 'application/vnd.github+json'}))
        v = str(r.get('tag_name', '')).lstrip('v')
        liens = {a['name']: a['browser_download_url'] for a in r.get('assets', [])}
        notes = r.get('body') or ''
    elif u.source == 'gitlab':
        h = {'PRIVATE-TOKEN': jeton} if jeton else {}
        r = json.loads(_get(u.url.rstrip('/') + '/releases/permalink/latest', h))
        v = str(r.get('tag_name', '')).lstrip('v')
        liens = {a['name']: a.get('direct_asset_url') or a['url'] for a in r.get('assets', {}).get('links', [])}
        notes = r.get('description') or ''
    elif u.source == 'http':
        base = u.url.rstrip('/')
        r = json.loads(_get(base + '/latest.json'))
        v = str(r.get('version', ''))
        liens = {f'kbmc-{v}.tar.gz': f'{base}/kbmc-{v}.tar.gz', 'SHA256SUMS': f'{base}/SHA256SUMS'}
        notes = r.get('notes') or ''
    else:
        raise ErreurMaj('source « fichier déposé » : déposer l\'archive kbmc-<version>.tar.gz')
    if not re.fullmatch(VERSION_RE, v):
        raise ErreurMaj(f'version publiée illisible : {v!r}')
    return {'version': v, 'notes': notes[:20000], 'archive': liens.get(f'kbmc-{v}.tar.gz'),
            'sommes': liens.get('SHA256SUMS')}


def controler_archive(chemin: str) -> str:
    """Archive kbmc-<v>.tar.gz : membres sous kbmc-<v>/ seulement (pas de lien, pas de « .. »), code présent.
    → version."""
    try:
        t = tarfile.open(chemin, 'r:gz')
    except (tarfile.TarError, OSError) as e:
        raise ErreurMaj(f'archive illisible : {e}') from None
    with t:
        noms = t.getmembers()
        if not noms:
            raise ErreurMaj('archive vide')
        racine = noms[0].name.split('/')[0]
        m = re.fullmatch(r'kbmc-([0-9]+\.[0-9]+\.[0-9]+)', racine)
        if not m:
            raise ErreurMaj(f'archive inattendue : {racine}')
        for x in noms:
            p = x.name.split('/')
            if p[0] != racine or '..' in p or x.name.startswith('/') or not (x.isfile() or x.isdir()):
                raise ErreurMaj(f'membre refusé : {x.name}')
            if len(p) > 1 and p[1] not in INCLUS:
                raise ErreurMaj(f'membre refusé : {x.name}')
        f = t.extractfile(f'{racine}/kbmc/__init__.py')
        if f is None or f"VERSION = '{m.group(1)}'" not in f.read().decode():
            raise ErreurMaj('version de l\'archive différente de son nom')
    return m.group(1)


def sha256(chemin: str) -> str:
    h = hashlib.sha256()
    with open(chemin, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def telecharger(info: dict, dossier: str) -> tuple[str, str]:
    """Archive et SHA256SUMS de la source → (chemin, sha256), empreinte contrôlée."""
    if not info.get('archive') or not info.get('sommes'):
        raise ErreurMaj(f'release {info.get("version")} sans archive kbmc-{info.get("version")}.tar.gz ou SHA256SUMS')
    os.makedirs(dossier, exist_ok=True)
    nom = f'kbmc-{info["version"]}.tar.gz'
    sommes = _get(info['sommes'], limite=1 << 20).decode()
    attendu = next((l.split()[0] for l in sommes.splitlines() if l.split()[-1:] == [nom]), None)
    if not attendu:
        raise ErreurMaj(f'{nom} absent de SHA256SUMS')
    chemin = os.path.join(dossier, nom)
    with open(chemin, 'wb') as f:
        f.write(_get(info['archive']))
    h = sha256(chemin)
    if h != attendu.lower():
        os.unlink(chemin)
        raise ErreurMaj(f'empreinte SHA-256 de {nom} différente de SHA256SUMS')
    return chemin, h
