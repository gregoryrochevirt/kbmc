"""Base SQLite de l'appliance : configuration (état désiré), secrets chiffrés, état et journaux des BMC simulées,
tâches, cache de médias, journal des requêtes, audit."""
from __future__ import annotations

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
  vu REAL NOT NULL, role TEXT NOT NULL DEFAULT 'viewer', csrf TEXT NOT NULL DEFAULT '');
'''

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
    c.commit()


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


def audit(acteur: str, action: str, cible: str = '', detail: dict | None = None):
    x('INSERT INTO audit(ts, acteur, action, cible, detail) VALUES(?,?,?,?,?)',
      (time.time(), acteur, action, cible, json.dumps(detail or {}, ensure_ascii=False)))


def purger(jours_requetes: int):
    lim = time.time() - jours_requetes * 86400
    x('DELETE FROM requetes WHERE ts < ?', (lim,))
    x('DELETE FROM sessions WHERE vu < ?', (time.time() - 86400,))
