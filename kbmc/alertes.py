"""Alertes par e-mail et journaux envoyés à un serveur syslog distant.

Alertes : serveur d'envoi SMTP (relais, Gmail, Microsoft 365, Outlook.com ; mot de passe ou mot de passe
d'application), destinataires, e-mail d'essai, e-mail à chaque nouveau problème (au plus un par problème et par
heure), rapport programmé (quotidien ou hebdomadaire). Problèmes en cours : erreurs récentes du service (écoutes des
BMC, hyperviseurs, médias) et disque des médias plein à plus de 90 %.
Syslog : RFC 5424 en UDP, TCP ou TLS (trames préfixées par leur longueur, RFC 6587 / 5425), journaux du service et
entrées d'audit. Tampon des 5000 dernières lignes du journal du service pour le paquet de support.
"""
from __future__ import annotations

import collections
import datetime as dt
import json
import logging
import smtplib
import socket
import ssl
import threading
import time
from email.message import EmailMessage

FOURNISSEURS = {                      # serveur, port, sécurité par défaut
    'relay': (None, 587, 'starttls'),
    'gmail': ('smtp.gmail.com', 587, 'starttls'),
    'm365': ('smtp.office365.com', 587, 'starttls'),
    'outlook': ('smtp-mail.outlook.com', 587, 'starttls'),
}


class ErreurEnvoi(Exception):
    pass


# --------------------------------------------------------------------------------------------- e-mail
def envoyer(a, mot_de_passe: str | None, sujet: str, texte: str, destinataires: list[str] | None = None):
    hote = a.host or FOURNISSEURS[a.provider][0]
    if not hote or not a.sender:
        raise ErreurEnvoi('alertes : serveur, expéditeur et destinataires obligatoires')
    dest = destinataires or a.recipients
    if not dest:
        raise ErreurEnvoi('alertes : serveur, expéditeur et destinataires obligatoires')
    m = EmailMessage()
    m['From'], m['To'], m['Subject'] = a.sender, ', '.join(dest), sujet
    m['Date'] = dt.datetime.now(dt.timezone.utc).strftime('%a, %d %b %Y %H:%M:%S +0000')
    m.set_content(texte)
    ctx = ssl.create_default_context()
    try:
        if a.security == 'tls':
            s = smtplib.SMTP_SSL(hote, a.port, timeout=20, context=ctx)
        else:
            s = smtplib.SMTP(hote, a.port, timeout=20)
        with s:
            s.ehlo()
            if a.security == 'starttls':
                s.starttls(context=ctx)
                s.ehlo()
            if a.username:
                s.login(a.username, mot_de_passe or '')
            s.send_message(m)
    except (OSError, smtplib.SMTPException) as e:
        raise ErreurEnvoi(f'envoi refusé : {e}') from None


def problemes(etat_service, cache: dict | None) -> list[dict]:
    """Problèmes en cours : erreurs du service des 24 dernières heures (dernière occurrence par objet et message),
    disque des médias plein à plus de 90 %."""
    t = time.time()
    vus = {}
    for e in getattr(etat_service, 'erreurs', [])[-200:]:
        if t - e.get('ts', 0) < 86400:
            vus[(e.get('objet'), e.get('message'))] = e
    out = [{'ts': e['ts'], 'objet': e.get('objet', ''), 'message': e.get('message', '')} for e in vus.values()]
    if cache and cache.get('total') and cache.get('libre') is not None:
        if (cache['total'] - cache['libre']) / cache['total'] > 0.9:
            out.append({'ts': t, 'objet': 'media', 'message': 'disque des médias plein à plus de 90 %'})
    return sorted(out, key=lambda x: -x['ts'])


# --------------------------------------------------------------------------------------------- syslog RFC 5424
SEVERITE = {logging.CRITICAL: 2, logging.ERROR: 3, logging.WARNING: 4, logging.INFO: 6, logging.DEBUG: 7}


def trame(hote: str, severite: int, msgid: str, message: str, facilite: int = 16) -> bytes:
    """<PRI>1 HORODATAGE HÔTE kbmc PROCID MSGID - MESSAGE (facilité local0)."""
    h = dt.datetime.now(dt.timezone.utc).isoformat(timespec='milliseconds').replace('+00:00', 'Z')
    m = message.replace('\n', ' ')[:4000]
    return f'<{facilite * 8 + severite}>1 {h} {hote or "-"} kbmc {__import__("os").getpid()} {msgid or "-"} - {m}'.encode()


class Syslog:
    """Envoi non bloquant (file d'attente, fil dédié) ; configuration relue à chaque changement."""

    def __init__(self):
        self.cfg = None
        self.hote = socket.gethostname()
        self._file: collections.deque = collections.deque(maxlen=2000)
        self._evt = threading.Event()
        self._sock = None
        self.derniere_erreur = None
        threading.Thread(target=self._boucle, daemon=True, name='kbmc-syslog').start()

    def configurer(self, cfg):
        if cfg != self.cfg:
            self.cfg = cfg
            self._fermer()

    def envoyer(self, severite: int, msgid: str, message: str):
        if self.cfg is not None and self.cfg.enabled:
            self._file.append(trame(self.hote, severite, msgid, message))
            self._evt.set()

    def essai(self) -> None:
        """Message d'essai envoyé tout de suite ; erreur de connexion remontée."""
        if self.cfg is None or not self.cfg.host:
            raise ErreurEnvoi('syslog : serveur obligatoire')
        self._fermer()
        self._emettre(trame(self.hote, 6, 'test', 'kbmc : message d\'essai / test message'))

    def _fermer(self):
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
        self._sock = None

    def _emettre(self, t: bytes):
        c = self.cfg
        try:
            if c.protocol == 'udp':
                with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                    s.sendto(t, (c.host, c.port))
                return
            if self._sock is None:
                s = socket.create_connection((c.host, c.port), timeout=10)
                if c.protocol == 'tls':
                    ctx = ssl.create_default_context(cadata=c.ca_pem or None)
                    s = ctx.wrap_socket(s, server_hostname=c.host)
                self._sock = s
            self._sock.sendall(str(len(t)).encode() + b' ' + t)
        except (OSError, ssl.SSLError) as e:
            self._fermer()
            raise ErreurEnvoi(f'syslog injoignable : {e}') from None

    def _boucle(self):
        while True:
            self._evt.wait(5)
            self._evt.clear()
            while self._file and self.cfg is not None and self.cfg.enabled:
                t = self._file[0]
                try:
                    self._emettre(t)
                    self._file.popleft()
                    self.derniere_erreur = None
                except ErreurEnvoi as e:
                    self.derniere_erreur = str(e)
                    break


class Tampon(logging.Handler):
    """Dernières lignes du journal du service (paquet de support) et relais vers syslog."""

    def __init__(self, syslog: Syslog | None = None, n: int = 5000):
        super().__init__(logging.INFO)
        self.lignes: collections.deque = collections.deque(maxlen=n)
        self.syslog = syslog
        self.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(name)s %(message)s'))

    def emit(self, r: logging.LogRecord):
        try:
            texte = self.format(r)
        except Exception:  # noqa: BLE001
            return
        self.lignes.append(texte)
        if self.syslog is not None and not r.name.startswith('kbmc.alertes'):
            self.syslog.envoyer(SEVERITE.get(r.levelno, 6), r.name, f'{r.levelname} {r.getMessage()}')


def ligne_audit(r: dict) -> str:
    return json.dumps({k: r.get(k) for k in ('acteur', 'action', 'cible', 'methode', 'resultat', 'adresse')},
                      ensure_ascii=False)


class Veilleur:
    """Appelé chaque minute par le service : e-mail à chaque nouveau problème (au plus un par problème et par
    heure) et rapport programmé (quotidien ou hebdomadaire le lundi, à l'heure choisie, heure de l'appliance)."""

    def __init__(self, store):
        self.store = store
        self.envoyes: dict = {}

    def tick(self, A, etat_service, maintenant: float | None = None):
        a = A.config.alerts
        if not a.enabled:
            return
        t = maintenant or time.time()
        pbs = problemes(etat_service, A.cache.occupation())
        nouveaux = [p for p in pbs if t - self.envoyes.get((p['objet'], p['message']), 0) > 3600]
        hote = A.config.system.hostname
        if nouveaux:
            texte = '\n'.join(f'- {p["objet"]} : {p["message"]}' for p in nouveaux)
            envoyer(a, A.secrets.smtp_password, f'[kbmc {hote}] Problème / Problem ({len(nouveaux)})',
                    f'Problèmes en cours / Current problems :\n{texte}\n')
            for p in nouveaux:
                self.envoyes[(p['objet'], p['message'])] = t
            self.store.kv_set('alertes-dernier', {'ts': t, 'n': len(nouveaux)})
        if a.report != 'off':
            loc = time.localtime(t)
            jour = time.strftime('%Y-%m-%d', loc)
            if loc.tm_hour == a.report_hour and (a.report == 'daily' or loc.tm_wday == 0) \
                    and self.store.kv_get('rapport-dernier') != jour:
                lignes = [f'kbmc {hote}', f'BMC simulées / simulated BMCs : {len(A.config.bmcs)}',
                          f'Problèmes en cours / current problems : {len(pbs)}']
                lignes += [f'- {p["objet"]} : {p["message"]}' for p in pbs[:50]]
                envoyer(a, A.secrets.smtp_password, f'[kbmc {hote}] Rapport / Report {jour}', '\n'.join(lignes) + '\n')
                self.store.kv_set('rapport-dernier', jour)
