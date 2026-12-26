"""Base SQLite de l'appliance : configuration (état désiré), secrets chiffrés, état et journaux des BMC simulées,
tâches, cache de médias, journal des requêtes, audit (empreintes chaînées), sessions, jetons d'API, révisions de la
configuration."""
from __future__ import annotations

import contextvars
import hashlib
import json
import os
import sqlite3
import threading
import time

SCHEMA = '''
CREATE TABLE IF NOT EXISTS kv(cle TEXT PRIMARY KEY, valeur TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS etat(bmc TEXT PRIMARY KEY, json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS journal(id INTEGER PRIMARY KEY AUTOINCREMENT, bmc TEXT NOT NULL, type TEXT NOT NULL,
  ts REAL NOT NULL, severite TEXT NOT NULL, msgid TEXT NOT NULL, message TEXT NOT NULL, categorie TEXT NOT NULL,
  agent TEXT NOT NULL DEFAULT '');
CREATE INDEX IF NOT EXISTS journal_bmc ON journal(bmc, type, id);
CREATE TABLE IF NOT EXISTS jobs(bmc TEXT NOT NULL, jid TEXT NOT NULL, ts REAL NOT NULL, json TEXT NOT NULL,
  PRIMARY KEY(bmc, jid));
CREATE TABLE IF NOT EXISTS requetes(id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, bmc TEXT NOT NULL,
  proto TEXT NOT NULL, client TEXT NOT NULL, methode TEXT NOT NULL, chemin TEXT NOT NULL, statut INTEGER NOT NULL,
  ms INTEGER NOT NULL, implemente INTEGER NOT NULL, outil TEXT NOT NULL DEFAULT '');
CREATE INDEX IF NOT EXISTS requetes_bmc ON requetes(bmc, id);
CREATE INDEX IF NOT EXISTS requetes_ni ON requetes(implemente, id);
CREATE TABLE IF NOT EXISTS medias(sha256 TEXT PRIMARY KEY, taille INTEGER NOT NULL, source TEXT NOT NULL,
  nom TEXT NOT NULL, cree REAL NOT NULL, utilise REAL NOT NULL, local INTEGER NOT NULL DEFAULT 1,
  datastores TEXT NOT NULL DEFAULT '[]');
CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, acteur TEXT NOT NULL,
  action TEXT NOT NULL, cible TEXT NOT NULL, detail TEXT NOT NULL DEFAULT '{}');
CREATE TABLE IF NOT EXISTS sessions(jeton TEXT PRIMARY KEY, utilisateur TEXT NOT NULL, cree REAL NOT NULL,
  vu REAL NOT NULL, role TEXT NOT NULL DEFAULT 'reader', csrf TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS jetons(id TEXT PRIMARY KEY, nom TEXT NOT NULL, role TEXT NOT NULL, empreinte TEXT NOT NULL UNIQUE,
  cree REAL NOT NULL, cree_par TEXT NOT NULL, expire REAL, dernier REAL);
CREATE TABLE IF NOT EXISTS revisions(id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, auteur TEXT NOT NULL,
  action TEXT NOT NULL, config TEXT NOT NULL);
'''
# colonnes ajoutées après la 0.2.0 (bases existantes)
MIGRATIONS = [
    "ALTER TABLE sessions ADD COLUMN methode TEXT NOT NULL DEFAULT 'local'",
    "ALTER TABLE audit ADD COLUMN methode TEXT NOT NULL DEFAULT ''",
    "ALTER TABLE audit ADD COLUMN resultat TEXT NOT NULL DEFAULT 'ok'",
    "ALTER TABLE audit ADD COLUMN adresse TEXT NOT NULL DEFAULT ''",
    "ALTER TABLE audit ADD COLUMN empreinte TEXT NOT NULL DEFAULT ''",
]
# contexte de la requête en cours, repris par audit() : méthode de connexion (local, oidc, ad, jeton, console) et
# adresse du client
CONTEXTE: contextvars.ContextVar[dict] = contextvars.ContextVar('kbmc_audit', default={})

_local = threading.local()
_chemin: str | None = None
_verrou = threading.RLock()


def ouvrir(chemin: str):
    global _chemin
    os.makedirs(os.path.dirname(chemin) or '.', exist_ok=True)
    _chemin = chemin
    _local.__dict__.clear()
    c = _cnx()
    c.executescript(SCHEMA)
    for m in MIGRATIONS:
        try:
            c.execute(m)
        except sqlite3.OperationalError:
            pass                                  # colonne déjà présente
    c.commit()
    _chainer_anciennes()


def _cnx() -> sqlite3.Connection:
    c = getattr(_local, 'c', None)
    if c is None or getattr(_local, 'chemin', None) != _chemin:
        if _chemin is None:
            raise RuntimeError('base non ouverte')
        c = sqlite3.connect(_chemin, timeout=30, isolation_level=None)
        c.row_factory = sqlite3.Row
        c.execute('PRAGMA journal_mode=WAL')
        c.execute('PRAGMA busy_timeout=30000')
        _local.c, _local.chemin = c, _chemin
    return c


def q(sql: str, args=()) -> list[dict]:
    return [dict(r) for r in _cnx().execute(sql, args).fetchall()]


def x(sql: str, args=()) -> int:
    with _verrou:
        cur = _cnx().execute(sql, args)
        return cur.lastrowid


def kv_get(cle: str, defaut=None):
    r = q('SELECT valeur FROM kv WHERE cle=?', (cle,))
    return json.loads(r[0]['valeur']) if r else defaut


def kv_set(cle: str, valeur):
    x('INSERT INTO kv(cle, valeur) VALUES(?, ?) ON CONFLICT(cle) DO UPDATE SET valeur=excluded.valeur',
      (cle, json.dumps(valeur)))


CHAMPS_AUDIT = ('ts', 'acteur', 'action', 'cible', 'detail', 'methode', 'resultat', 'adresse')


def _empreinte(prec: str, r: dict) -> str:
    donnees = json.dumps([prec] + [r[k] for k in CHAMPS_AUDIT], ensure_ascii=False, separators=(',', ':'))
    return hashlib.sha256(donnees.encode()).hexdigest()


def _chainer_anciennes():
    """Entrées écrites avant la chaîne d'empreintes (0.2.0) : chaînées une fois, dans l'ordre."""
    with _verrou:
        lignes = q("SELECT * FROM audit WHERE empreinte='' ORDER BY id")
        if not lignes:
            return
        for r in lignes:
            p = q('SELECT empreinte FROM audit WHERE id < ? ORDER BY id DESC LIMIT 1', (r['id'],))
            x('UPDATE audit SET empreinte=? WHERE id=?', (_empreinte(p[0]['empreinte'] if p else '', r), r['id']))


AUDIT_ECOUTEURS: list = []          # rappels après chaque entrée (envoi syslog)


def audit(acteur: str, action: str, cible: str = '', detail: dict | None = None, methode: str | None = None,
          resultat: str = 'ok', adresse: str | None = None):
    ctx = CONTEXTE.get()
    r = {'ts': time.time(), 'acteur': acteur, 'action': action, 'cible': cible,
         'detail': json.dumps(detail or {}, ensure_ascii=False), 'methode': methode or ctx.get('methode', ''),
         'resultat': resultat, 'adresse': adresse if adresse is not None else ctx.get('adresse', '')}
    with _verrou:
        p = q('SELECT empreinte FROM audit ORDER BY id DESC LIMIT 1')
        r['empreinte'] = _empreinte(p[0]['empreinte'] if p else '', r)
        x('INSERT INTO audit(ts, acteur, action, cible, detail, methode, resultat, adresse, empreinte) '
          'VALUES(?,?,?,?,?,?,?,?,?)', tuple(r[k] for k in (*CHAMPS_AUDIT, 'empreinte')))
    for f in list(AUDIT_ECOUTEURS):
        try:
            f(r)
        except Exception:  # noqa: BLE001 — un envoi syslog en échec ne bloque pas l'audit
            pass


def verifier_audit() -> dict:
    """Recalcule la chaîne d'empreintes : première entrée modifiée, supprimée ou insérée."""
    prec, n = '', 0
    for r in q('SELECT * FROM audit ORDER BY id'):
        if _empreinte(prec, r) != r['empreinte']:
            return {'ok': False, 'entrees': n, 'rupture': r['id']}
        prec, n = r['empreinte'], n + 1
    return {'ok': True, 'entrees': n, 'rupture': None}


def revision(auteur: str, action: str, config: dict):
    x('INSERT INTO revisions(ts, auteur, action, config) VALUES(?,?,?,?)',
      (time.time(), auteur, action, json.dumps(config, ensure_ascii=False)))
    x('DELETE FROM revisions WHERE id NOT IN (SELECT id FROM revisions ORDER BY id DESC LIMIT 200)')


def purger(jours_requetes: int):
    lim = time.time() - jours_requetes * 86400
    x('DELETE FROM requetes WHERE ts < ?', (lim,))
    x('DELETE FROM sessions WHERE vu < ?', (time.time() - 86400,))
