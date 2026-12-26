"""Service kbmc : interface d'administration et, pour chaque BMC simulée, son IP dédiée (alias sur la carte
hors bande), son serveur HTTPS (web + Redfish), son SSH (racadm) et son IPMI. Les écoutes suivent la configuration :
toute modification (interface, API, fichier de configuration) est appliquée sans redémarrer le service.

Variables d'environnement (valeurs par défaut de l'appliance) :
  KBMC_DATA=/var/lib/kbmc          état (base, clés, cache de médias)
  KBMC_ADMIN_BIND=auto             « auto » : IP de la carte d'administration, port 443 ; sinon ip:port
  KBMC_NO_ALIAS=0                  1 : ne pas poser les IP dédiées (elles existent déjà sur la machine)
  KBMC_DEV_PORTS=                  base de ports pour un poste de développement (HTTPS = base+n, SSH = base+100+n,
                                   IPMI = base+200+n) ; les BMC écoutent alors toutes sur KBMC_DEV_IP
"""
from __future__ import annotations

import asyncio
import contextlib
import ipaddress
import logging
import os
import signal
import shutil
import subprocess
import threading
import time

import uvicorn

from . import admin, alertes, bmcapp, crypto, engine, ipmi, ports, sauvegarde, sshd, store

log = logging.getLogger('kbmc')


class Serveur(uvicorn.Server):
    """Serveur uvicorn sans gestion des signaux (plusieurs serveurs dans une même boucle)."""

    @contextlib.contextmanager
    def capture_signals(self):
        yield

    def install_signal_handlers(self):
        return


async def servir(srv: uvicorn.Server, quoi: str, service: 'Service'):
    """uvicorn termine par SystemExit quand l'écoute échoue : l'erreur reste propre à ce serveur."""
    try:
        await srv.serve()
    except SystemExit:
        service.erreur(quoi, f'écoute {srv.config.host}:{srv.config.port} impossible (adresse ou port occupé)')


def _ip(*args) -> subprocess.CompletedProcess:
    return subprocess.run(['ip', *args], capture_output=True, text=True, timeout=10)


class Service:
    def __init__(self, dossier: str):
        self.dossier = dossier
        self.app = engine.Appliance(dossier)
        self.boucle: asyncio.AbstractEventLoop | None = None
        self.ecoutes: dict[str, dict] = {}          # bmc → {https, ssh, ipmi, signature}
        self._obj: dict[str, dict] = {}
        self.erreurs: list[dict] = []
        self.ip_admin: str | None = None
        self.dev_ports = int(os.environ.get('KBMC_DEV_PORTS') or 0)
        self.dev_ip = os.environ.get('KBMC_DEV_IP', '127.0.0.1')
        self.sans_alias = os.environ.get('KBMC_NO_ALIAS') == '1' or bool(self.dev_ports)
        self._verrou = asyncio.Lock()
        self.arret = threading.Event()
        self.sauvegardes = sauvegarde.Sauvegardes(self.app, self)

    # ---------------------------------------------------------------- réseau
    def carte_admin(self) -> str:
        c = self.app.config.network.admin.interface
        if c:
            return c
        r = _ip('-o', 'route', 'show', 'default')
        p = r.stdout.split()
        if 'dev' in p:
            return p[p.index('dev') + 1]
        r = _ip('-o', 'link', 'show')
        for ligne in r.stdout.splitlines():
            n = ligne.split(':')[1].strip().split('@')[0]
            if n.startswith(('en', 'eth')):
                return n
        return 'eth0'

    def carte_oob(self) -> str:
        o = self.app.config.network.oob
        base = o.interface or self.carte_admin()
        if o.vlan:
            nom = f'{base}.{o.vlan}'[:15]
            if _ip('link', 'show', nom).returncode != 0:
                r = _ip('link', 'add', 'link', base, 'name', nom, 'type', 'vlan', 'id', str(o.vlan))
                if r.returncode != 0:
                    self.erreur('reseau', f'VLAN {o.vlan} : {r.stderr.strip()}')
            _ip('link', 'set', nom, 'up')
            return nom
        return base

    def detecter_ip_admin(self) -> str | None:
        a = self.app.config.network.admin.address
        if a:
            return a.split('/')[0]
        dediees = {b.network.address.split('/')[0] for b in self.app.config.bmcs}
        r = _ip('-o', '-4', 'addr', 'show', 'dev', self.carte_admin(), 'scope', 'global')
        for ligne in r.stdout.splitlines():
            ip = ligne.split()[3].split('/')[0]
            if ip not in dediees:
                return ip
        return None

    def reseau_bmc(self) -> ipaddress.IPv4Network | None:
        """Réseau proposé pour les IP dédiées : celui de la carte hors bande."""
        r = _ip('-o', '-4', 'addr', 'show', 'dev', self.carte_oob(), 'scope', 'global')
        for ligne in r.stdout.splitlines():
            return ipaddress.ip_interface(ligne.split()[3]).network
        if self.app.config.bmcs:
            return ipaddress.ip_interface(self.app.config.bmcs[0].network.address).network
        return None

    def poser_alias(self, adresse: str, n: int) -> None:
        if self.sans_alias:
            return
        carte = self.carte_oob()
        r = _ip('-o', '-4', 'addr', 'show', 'dev', carte)
        if f' {adresse} ' in r.stdout + ' ':
            return
        r = _ip('addr', 'add', adresse, 'dev', carte, 'label', f'{carte}:k{n}'[:15])
        if r.returncode != 0 and 'File exists' not in r.stderr:
            raise OSError(f'IP {adresse} : {r.stderr.strip()}')
        subprocess.run(['arping', '-c', '2', '-U', '-I', carte, adresse.split('/')[0]], capture_output=True,
                       timeout=10)

    def retirer_alias(self, adresse: str) -> None:
        if self.sans_alias:
            return
        _ip('addr', 'del', adresse, 'dev', self.carte_oob())

    def erreur(self, quoi: str, message: str):
        log.error('%s : %s', quoi, message)
        self.erreurs.append({'ts': time.time(), 'objet': quoi, 'message': message})
        self.erreurs = self.erreurs[-100:]

    # ---------------------------------------------------------------- écoutes des BMC
    def _ports(self, b, n: int) -> tuple[str, int, int, int]:
        if self.dev_ports:
            return self.dev_ip, self.dev_ports + n, self.dev_ports + 100 + n, self.dev_ports + 200 + n
        s = b.services
        return b.network.address.split('/')[0], s.https_port, s.ssh_port, s.ipmi_port

    def _signature(self, b) -> str:
        return b.model_dump_json(exclude={'accounts'}) + str(self.app.secrets.bmc_keys.get(b.id, ''))[:80] + \
            str(sorted((a.username, a.role, a.enabled, a.ipmi, self.app.secrets.bmc_passwords.get(b.id, {}).get(
                a.username, '')) for a in b.accounts))

    def ports_ouverts(self) -> tuple[set[int], set[int]]:
        """Ports TCP et UDP que le pare-feu de l'appliance doit laisser entrer (kbmc.ports.ports_ecoute)."""
        return ports.ports_ecoute(self.app.config, os.environ.get('KBMC_ADMIN_BIND', 'auto'))

    def regler_pare_feu(self) -> None:
        """Ensembles nftables ports_tcp / ports_udp de la table inet filtre (appliance/nftables.conf)."""
        if self.dev_ports or self.sans_alias or not shutil.which('nft'):
            return
        tcp, udp = self.ports_ouverts()
        regles = ''.join(f'flush set inet filtre {n}\nadd element inet filtre {n} {{ {", ".join(map(str, sorted(v)))} }}\n'
                         for n, v in (('ports_tcp', tcp), ('ports_udp', udp)))
        r = subprocess.run(['nft', '-f', '-'], input=regles, capture_output=True, text=True, timeout=10)
        if r.returncode != 0:
            self.erreur('pare-feu', r.stderr.strip() or 'nft')

    async def reconcilier(self):
        await asyncio.to_thread(self.regler_pare_feu)
        async with self._verrou:
            voulues = {b.id: b for b in self.app.config.bmcs}
            for bid in list(self._obj):
                b = voulues.get(bid)
                if b is None or self._obj[bid]['signature'] != self._signature(b):
                    await self.arreter_bmc(bid, retirer_ip=b is None or
                                           b.network.address != self._obj[bid]['adresse'])
            for n, (bid, b) in enumerate(voulues.items(), start=1):
                if bid not in self._obj:
                    await self.demarrer_bmc(b, n)

    async def demarrer_bmc(self, b, n: int):
        sim = self.app.bmc(b.id)
        hote, p_https, p_ssh, p_ipmi = self._ports(b, n)
        o = {'signature': self._signature(b), 'adresse': b.network.address, 'serveurs': [], 'ipmi': None,
             'ssh': None, 'taches': []}
        self._obj[b.id] = o
        e = {'ip': hote, 'https': None, 'ssh': None, 'ipmi': None}
        self.ecoutes[b.id] = e
        try:
            await asyncio.to_thread(self.poser_alias, b.network.address, n)
        except OSError as x:
            self.erreur(b.id, str(x))
            return
        try:
            cert, cle = await asyncio.to_thread(self.app.certificat, b.id)
            o['signature'] = self._signature(next(x for x in self.app.config.bmcs if x.id == b.id))
            tls = os.path.join(self.dossier, 'tls')
            os.makedirs(tls, mode=0o700, exist_ok=True)
            fc, fk = os.path.join(tls, f'{b.id}.crt'), os.path.join(tls, f'{b.id}.key')
            with open(fc, 'w') as f:
                f.write(cert)
            fd = os.open(fk, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, 'w') as f:
                f.write(cle)
            if b.services.https:
                cfg = uvicorn.Config(bmcapp.creer(sim), host=hote, port=p_https, ssl_certfile=fc, ssl_keyfile=fk,
                                     log_level='warning', access_log=False, proxy_headers=False,
                                     server_header=False, ws_max_size=16 << 20, timeout_keep_alive=30,
                                     ws='websockets')
                srv = Serveur(cfg)
                o['serveurs'].append(srv)
                o['taches'].append(asyncio.create_task(servir(srv, b.id, self)))
                e['https'] = p_https
        except Exception as x:  # noqa: BLE001 — une BMC en erreur ne doit pas arrêter les autres
            self.erreur(b.id, f'HTTPS : {x}')
        if b.services.ssh:
            try:
                o['ssh'] = await sshd.demarrer(sim, hote, p_ssh, self.dossier)
                e['ssh'] = p_ssh
            except OSError as x:
                self.erreur(b.id, f'SSH : {x}')
        if b.services.ipmi_lan:
            try:
                o['ipmi'] = await asyncio.to_thread(ipmi.BmcIpmi, sim, hote, p_ipmi)
                ipmi.demarrer_boucle()
                e['ipmi'] = p_ipmi
            except OSError as x:
                self.erreur(b.id, f'IPMI : {x}')
        log.info('BMC %s : %s https=%s ssh=%s ipmi=%s (VM %s)', b.id, hote, e['https'], e['ssh'], e['ipmi'], b.vm.name)

    async def arreter_bmc(self, bid: str, retirer_ip: bool = True):
        o = self._obj.pop(bid, None)
        self.ecoutes.pop(bid, None)
        if not o:
            return
        for s in o['serveurs']:
            s.should_exit = True
        for t in o['taches']:
            try:
                await asyncio.wait_for(t, 10)
            except (asyncio.TimeoutError, Exception):  # noqa: BLE001
                t.cancel()
        if o['ssh'] is not None:
            o['ssh'].close()
        if o['ipmi'] is not None:
            o['ipmi'].fermer()
        if retirer_ip:
            await asyncio.to_thread(self.retirer_alias, o['adresse'])
        log.info('BMC %s arrêtée', bid)

    def sur_changement(self):
        try:      # l'unité kbmc-systeme.path (root) applique réseau, nom et fuseau horaire de la configuration
            with open(os.path.join(self.dossier, 'systeme.demande'), 'w') as f:
                f.write(str(time.time()))
        except OSError as x:
            log.warning('demande d\'application du système : %s', x)
        if self.boucle is not None:
            self.boucle.call_soon_threadsafe(lambda: asyncio.ensure_future(self.reconcilier()))

    async def surveiller_alias(self):
        """Les IP dédiées sont reposées si un redémarrage du réseau les a retirées."""
        while not self.arret.is_set():
            await asyncio.sleep(30)
            for n, b in enumerate(self.app.config.bmcs, start=1):
                if b.id in self._obj:
                    try:
                        await asyncio.to_thread(self.poser_alias, b.network.address, n)
                    except OSError as x:
                        self.erreur(b.id, str(x))

    async def surveiller_alertes(self):
        v = alertes.Veilleur(store)
        while not self.arret.is_set():
            await asyncio.sleep(60)
            try:
                await asyncio.to_thread(v.tick, self.app, self)
            except alertes.ErreurEnvoi as x:
                log.warning('alertes : %s', x)

    async def surveiller_sauvegarde(self):
        """Sauvegarde planifiée de l'application : échéance contrôlée toutes les 30 s (sans rattrapage multiple)."""
        while not self.arret.is_set():
            await asyncio.sleep(30)
            try:
                await asyncio.to_thread(self.sauvegardes.tick)
            except Exception:  # noqa: BLE001 — une erreur inattendue ne doit pas arrêter le planificateur
                log.exception('sauvegarde planifiée')

    # ---------------------------------------------------------------- démarrage
    async def principal(self):
        self.boucle = asyncio.get_running_loop()
        self.app.ecouteurs.append(self.sur_changement)
        self.app.demarrer_surveillance(self.arret)
        self.ip_admin = self.detecter_ip_admin()
        self.app.ip_admin = self.ip_admin or ""         # lien « À propos » du bandeau des BMC
        lien = os.environ.get('KBMC_ADMIN_BIND', 'auto')
        if lien == 'auto':
            hote, port = self.ip_admin or '0.0.0.0', 443
        else:
            hote, _, p = lien.rpartition(':')
            port = int(p)
        cert, cle = self.certificat_admin()
        # journaux : tampon (paquet de support) et syslog distant (journaux du service et entrées d'audit)
        self.syslog = alertes.Syslog()
        self.syslog.configurer(self.app.config.syslog)
        self.tampon = alertes.Tampon(self.syslog)
        logging.getLogger().addHandler(self.tampon)
        store.AUDIT_ECOUTEURS.append(lambda r: self.syslog.envoyer(5 if r['resultat'] == 'ok' else 4, 'audit',
                                                                   alertes.ligne_audit(r)))
        self.app.ecouteurs.append(lambda: self.syslog.configurer(self.app.config.syslog))
        cfg = uvicorn.Config(admin.creer(self.app, self), host=hote, port=port, ssl_certfile=cert, ssl_keyfile=cle,
                             log_level='warning', access_log=False, server_header=False, proxy_headers=False)
        srv_admin = Serveur(cfg)
        if self.app.config.admin.password_hash is None:
            log.warning('premier démarrage : code d\'enrôlement dans %s', os.path.join(self.dossier, 'enroll-code'))
        await self.reconcilier()
        t_alias = asyncio.create_task(self.surveiller_alias())
        t_alertes = asyncio.create_task(self.surveiller_alertes())
        t_sauvegarde = asyncio.create_task(self.surveiller_sauvegarde())
        t_admin = asyncio.create_task(srv_admin.serve())
        log.info('kbmc : administration https://%s:%s/', hote, port)
        fin = asyncio.Event()
        for s in (signal.SIGTERM, signal.SIGINT):
            self.boucle.add_signal_handler(s, fin.set)
        await fin.wait()
        self.arret.set()
        srv_admin.should_exit = True
        t_alias.cancel()
        t_alertes.cancel()
        t_sauvegarde.cancel()
        for bid in list(self._obj):
            await self.arreter_bmc(bid, retirer_ip=True)
        await asyncio.wait_for(t_admin, 10)

    def certificat_admin(self) -> tuple[str, str]:
        tls = os.path.join(self.dossier, 'tls')
        os.makedirs(tls, mode=0o700, exist_ok=True)
        fc, fk = os.path.join(tls, 'admin.crt'), os.path.join(tls, 'admin.key')
        if not os.path.exists(fc):
            nom = self.app.config.system.hostname
            cert, cle = crypto.certificat_autosigne(nom, self.ip_admin, [nom])
            with open(fc, 'w') as f:
                f.write(cert)
            fd = os.open(fk, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, 'w') as f:
                f.write(cle)
            try:    # bannière de la console réécrite par root (kbmc-systeme.path) avec l'empreinte du certificat
                with open(os.path.join(self.dossier, 'systeme.demande'), 'w') as f:
                    f.write(str(time.time()))
            except OSError as x:
                log.warning('demande de bannière : %s', x)
        return fc, fk


def lancer():
    logging.basicConfig(level=os.environ.get('KBMC_LOG', 'INFO'), format='%(asctime)s %(levelname)s %(name)s %(message)s')
    logging.getLogger('asyncssh').setLevel(logging.WARNING)
    s = Service(os.environ.get('KBMC_DATA', '/var/lib/kbmc'))
    asyncio.run(s.principal())
