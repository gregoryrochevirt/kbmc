"""Ports de l'appliance kbmc vus du système : ports d'écoute calculés depuis la configuration (ouverts par le pare-feu
de l'appliance, appliance/nftables.conf) et relevé interne « ss -H -tulpn » comparé à ces ports.

Le tableau des flux, les schémas et la documentation ont une source unique : tools/docs/ports_data.py (page Ports
de l'interface : kbmc/static/admin/ports-data.js généré par tools/docs/schema-ports.py) ; tests/test_ports.py
vérifie que ses ports par défaut sont ceux du modèle de configuration et du pare-feu de l'OVA.
"""
from __future__ import annotations

import re


def ports_ecoute(config, lien_admin: str = 'auto') -> tuple[set[int], set[int]]:
    """Ports TCP et UDP en écoute sur l'appliance, donc ouverts par son pare-feu : administration et services des BMC
    déclarées (443, 22 et 623 toujours compris). lien_admin : valeur de KBMC_ADMIN_BIND (« auto » ou ip:port)."""
    tcp, udp = {22, 443}, {623}
    if lien_admin != 'auto':
        tcp.add(int(lien_admin.rpartition(':')[2]))
    for b in config.bmcs:
        s = b.services
        if s.https:
            tcp.add(s.https_port)
        if s.ssh:
            tcp.add(s.ssh_port)
        if s.ipmi_lan:
            udp.add(s.ipmi_port)
    return tcp, udp


SS = ['ss', '-H', '-tulpn']       # relevé interne : sockets TCP en écoute et UDP non connectées, sans résolution ;
#                                   le processus n'est nommé que pour les sockets du compte du service (kbmc)


def lire_ss(texte: str) -> list[dict]:
    """Lignes de « ss -H -tulpn » → [{proto, adresse, port, processus}] (adresses de bouclage comprises, IPv6 sans
    crochets ; processus vide quand ss ne peut pas le nommer)."""
    r = []
    for ligne in texte.splitlines():
        c = ligne.split()
        if len(c) < 5 or c[0] not in ('tcp', 'udp'):
            continue
        adresse, _, port = c[4].rpartition(':')
        if not port.isdigit():
            continue
        adresse = adresse.partition('%')[0].strip('[]')
        m = re.search(r'users:\(\("([^"]+)"', ligne)
        r.append({'proto': c[0].upper(), 'adresse': adresse, 'port': int(port), 'processus': m.group(1) if m else ''})
    return sorted(r, key=lambda x: (x['proto'], x['port'], x['adresse']))


def _bouclage(adresse: str) -> bool:
    return adresse.startswith('127.') or adresse == '::1'


def comparer(releve: list[dict], config, lien_admin: str = 'auto') -> dict:
    """Relevé interne comparé aux ports du tableau (ports_ecoute) : ports attendus absents du relevé et ports en écoute
    hors du tableau (adresses de bouclage exclues : elles ne sont pas joignables du réseau)."""
    tcp, udp = ports_ecoute(config, lien_admin)
    attendus = {('TCP', p) for p in tcp} | {('UDP', p) for p in udp}
    vus = {(x['proto'], x['port']) for x in releve if not _bouclage(x['adresse'])}
    return {'attendus': [{'proto': a, 'port': p} for a, p in sorted(attendus)],
            'manquants': [{'proto': a, 'port': p} for a, p in sorted(attendus - vus)],
            'inattendus': [{'proto': a, 'port': p} for a, p in sorted(vus - attendus)]}


__all__ = ['ports_ecoute', 'SS', 'lire_ss', 'comparer']
