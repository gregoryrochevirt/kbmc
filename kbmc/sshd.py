"""Shell SSH d'une BMC simulée, selon sa famille : racadm (« racadm>> », Dell), SMASH CLP (« </>hpiLO-> », HPE),
CLI Lenovo (« system> », XCC et IMM2) ; mode commande (`ssh root@bmc racadm getsysinfo`). Les commandes de console
série (vsp, console 1) relient la session au port série réseau de la VM jusqu'à la séquence Échap « ( ».
Authentification par les comptes de la BMC ; clé d'hôte propre à chaque BMC, conservée dans l'état de l'appliance."""
from __future__ import annotations

import asyncio
import logging
import os

import asyncssh

from . import lenovo_cli, racadm, smash, store

log = logging.getLogger('kbmc.ssh')
CLI = {'racadm': racadm, 'smash': smash, 'lenovo': lenovo_cli}


def module_cli(sim):
    return CLI[sim.persona.cli]


def invite(sim) -> str:
    m = module_cli(sim)
    return getattr(m, 'INVITE', 'racadm>>')


def cle_hote(dossier: str, bid: str) -> asyncssh.SSHKey:
    f = os.path.join(dossier, 'ssh', f'{bid}.key')
    os.makedirs(os.path.dirname(f), mode=0o700, exist_ok=True)
    if not os.path.exists(f):
        k = asyncssh.generate_private_key('ssh-ed25519')
        fd = os.open(f, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'wb') as h:
            h.write(k.export_private_key())
    return asyncssh.read_private_key(f)


class _Serveur(asyncssh.SSHServer):
    def __init__(self, sim):
        self.sim = sim
        self.compte = None

    def connection_made(self, conn):
        self.conn = conn

    def begin_auth(self, username):
        return True

    def password_auth_supported(self):
        return True

    def validate_password(self, username, password):
        a = self.sim.authentifier(username, password)
        pair = self.conn.get_extra_info('peername') or ('?', 0)
        if a is None:
            self.sim.lc('USR0031', f'Unable to log in for {username} from {pair[0]} using SSH.', 'Warning')
            return False
        self.compte = a
        self.conn.set_extra_info(kbmc_compte=(a.username, a.role))
        self.sim.lc('USR0030', f'Successfully logged in using {a.username}, from {pair[0]} and SSH.')
        return True


async def console_serie(sim, process, u: str) -> None:
    """Relie la session SSH au port série réseau de la VM (vsp d'iLO, console 1 de la CLI Lenovo) jusqu'à la
    séquence d'échappement Échap « ( » ou la fin du flux."""
    m = module_cli(sim)
    ecr = process.stdout.write
    try:
        hote = await asyncio.to_thread(sim.hyp.hote_serie, sim.vm)
    except Exception as e:  # noqa: BLE001 — erreur d'hyperviseur
        hote, cause = None, str(e)
    else:
        cause = 'the linked VM has no network serial port'
    if hote is None:
        ecr(f'Serial console unavailable: {cause}.\r\n')
        return
    try:
        lect, ecrit = await asyncio.wait_for(asyncio.open_connection(*hote), 10)
    except (OSError, asyncio.TimeoutError) as e:
        ecr(f'Serial console unavailable: {e}.\r\n')
        return
    sim.lc('SOL0001', 'Serial console session started over SSH.', agent=u)
    if m is smash:
        ecr('\r\nStarting virtual serial port.\r\nPress \'ESC (\' to return to the CLI Session.\r\n\r\n')
    else:
        ecr('\r\nPress ESC ( to terminate the session\r\n')
    echap = m.ECHAP.decode()

    async def vers_client():
        while True:
            b = await lect.read(4096)
            if not b:
                break
            ecr(b.decode('utf-8', 'replace'))

    tache = asyncio.create_task(vers_client())
    attente = ''              # Échap reçu en fin de bloc : on attend le caractère suivant avant de l'envoyer
    process.channel.set_line_mode(False)
    try:
        while not tache.done():
            try:
                x = await process.stdin.read(1024)
            except asyncssh.TerminalSizeChanged:
                continue
            if not x:
                break
            vu = attente + x
            if echap in vu:
                avant = vu.split(echap, 1)[0]
                if avant:
                    ecrit.write(avant.encode())
                break
            attente = echap[0] if vu.endswith(echap[0]) else ''
            ecrit.write((vu[:-1] if attente else vu).encode())
            await ecrit.drain()
    finally:
        tache.cancel()
        ecrit.close()
        process.channel.set_line_mode(True)
        ecr('\r\n')


async def _session(sim, process: asyncssh.SSHServerProcess):
    u, role = process.get_extra_info('kbmc_compte')
    client = (process.get_extra_info('peername') or ('?',))[0]
    m = module_cli(sim)
    etat = smash.Etat() if m is smash else None
    INVITE = invite(sim)

    async def lancer(ligne: str) -> int:
        if m is racadm:
            sortie, code = await asyncio.to_thread(racadm.executer, sim, ligne, u, role)
        else:
            sortie, code = await asyncio.to_thread(m.executer, sim, ligne, u, role, etat)
        process.stdout.write(sortie.replace('\n', '\r\n') if process.get_terminal_type() else sortie)
        implemente = m.implemente(sortie) if hasattr(m, 'implemente') else \
            not sortie.startswith('ERROR: Invalid subcommand')
        try:
            import time
            store.x('INSERT INTO requetes(ts, bmc, proto, client, methode, chemin, statut, ms, implemente, outil) '
                    'VALUES(?,?,?,?,?,?,?,?,?,?)', (time.time(), sim.id, 'ssh', client, sim.persona.cli, ligne[:500],
                                                    code, 0, 1 if implemente else 0, 'ssh'))
        except Exception:  # noqa: BLE001
            log.exception('journal ssh')
        return code

    try:
        if process.command:
            code = await lancer(process.command)
            process.exit(code)
            return
        tty = bool(process.get_terminal_type())
        if tty and hasattr(m, 'banniere'):
            process.stdout.write(m.banniere(sim).replace('{0}', u).replace('\n', '\r\n'))
        process.stdout.write(f'{INVITE}' if tty else '')
        while True:
            try:
                ligne = await process.stdin.readline()
            except asyncssh.TerminalSizeChanged:
                continue
            except (asyncssh.BreakReceived, asyncssh.SignalReceived):
                break
            if not ligne:
                break
            ligne = ligne.strip()
            if ligne in ('exit', 'quit', 'logout'):
                break
            if ligne and ligne.split()[0].lower() in getattr(m, 'SERIE', ()) and tty:
                await console_serie(sim, process, u)
            elif ligne:
                await lancer(ligne)
            process.stdout.write(f'{INVITE}' if tty else '')
        process.exit(0)
    except (BrokenPipeError, ConnectionError, asyncssh.Error):
        pass


async def demarrer(sim, hote: str, port: int, dossier: str):
    """Démarre l'écoute SSH de la BMC ; rend l'objet serveur (close() pour l'arrêter)."""
    cle = cle_hote(dossier, sim.id)
    return await asyncssh.create_server(
        lambda: _Serveur(sim), hote, port, server_host_keys=[cle], process_factory=lambda p: _session(sim, p),
        line_editor=True, server_version='OpenSSH_9.6', login_timeout=60, keepalive_interval=30,
        reuse_address=True)
