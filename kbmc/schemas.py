"""Schémas SVG de kbmc, dessinés à partir de valeurs réelles (interface d'administration) ou d'un exemple
(documentation, tools/docs/schemas.py).

Trois schémas :
  architecture — l'appliance, ses services, l'hyperviseur et les VM ;
  liaisons     — chaque BMC simulée ↔ son IP dédiée ↔ sa VM ↔ son hôte ;
  flux         — média virtuel (source → cache → datastore → lecteur de la VM), console et SOL.

Le SVG suit le thème du système (prefers-color-scheme) ou un thème imposé (« clair » / « sombre ») ; polices
de 12 px au moins, aucun texte gris sur fond noir. Les libellés existent en français et en anglais.
"""
from __future__ import annotations

from html import escape

TXT = {
    'fr': {
        'admin': 'Administrateur', 'navigateur': 'navigateur web', 'outils': 'Outils et opérateurs',
        'outils_s': 'navigateur, racadm, ipmitool, Ansible, scripts Redfish', 'appliance': 'Appliance kbmc',
        'adm_https': 'Administration HTTPS', 'bmcs': 'BMC simulées (une IP dédiée chacune)', 'web': 'Web + Redfish :443',
        'ssh': 'SSH racadm :22', 'ipmi': 'IPMI / SOL :623', 'cache': 'Cache de médias', 'base': 'État, journaux, tâches',
        'api': 'API vSphere (épinglée)', 'hyp': 'vCenter', 'hote': 'Hôte ESXi', 'vm': 'VM liée', 'eteinte': 'éteinte',
        'allumee': 'allumée', 'titre_arch': 'Architecture de l\'appliance', 'titre_liens': 'BMC simulée ↔ IP dédiée ↔ VM ↔ hyperviseur',
        'titre_flux': 'Média virtuel, console et SOL', 'source': 'Image ISO', 'source_s': 'HTTP(S), NFS, CIFS ou poste',
        'telech': 'téléchargée une fois', 'depot': 'déposée une fois par datastore', 'ds': 'Datastore', 'lecteur': 'Lecteur CD de la VM',
        'monte': 'monté pour de vrai', 'console': 'Console virtuelle', 'console_s': 'noVNC dans le navigateur',
        'relais': 'relais WebSocket de la BMC', 'webmks': 'Console de la VM', 'webmks_s': 'ticket WebMKS de l\'hôte',
        'sol': 'Serial over LAN', 'sol_s': 'ipmitool sol activate', 'serie': 'Port série réseau de la VM',
        'serie_s': 'TCP sur l\'hôte ESXi', 'aucune': 'Aucune BMC simulée déclarée', 'ip': 'IP dédiée', 'demarrage': 'démarrage unique',
        'demarrage_s': 'ordre de démarrage de la VM réglé, remis après le POST', 'legende': 'Simulateur kbmc — sans lien avec les éditeurs simulés',
    },
    'en': {
        'admin': 'Administrator', 'navigateur': 'web browser', 'outils': 'Tools and operators',
        'outils_s': 'browser, racadm, ipmitool, Ansible, Redfish scripts', 'appliance': 'kbmc appliance',
        'adm_https': 'HTTPS administration', 'bmcs': 'Simulated BMCs (one dedicated IP each)', 'web': 'Web + Redfish :443',
        'ssh': 'SSH racadm :22', 'ipmi': 'IPMI / SOL :623', 'cache': 'Media cache', 'base': 'State, logs, jobs',
        'api': 'vSphere API (pinned)', 'hyp': 'vCenter', 'hote': 'ESXi host', 'vm': 'Linked VM', 'eteinte': 'off',
        'allumee': 'on', 'titre_arch': 'Appliance architecture', 'titre_liens': 'Simulated BMC ↔ dedicated IP ↔ VM ↔ hypervisor',
        'titre_flux': 'Virtual media, console and SOL', 'source': 'ISO image', 'source_s': 'HTTP(S), NFS, CIFS or local file',
        'telech': 'downloaded once', 'depot': 'uploaded once per datastore', 'ds': 'Datastore', 'lecteur': 'VM CD drive',
        'monte': 'really mounted', 'console': 'Virtual console', 'console_s': 'noVNC in the browser',
        'relais': 'BMC WebSocket relay', 'webmks': 'VM console', 'webmks_s': 'host WebMKS ticket',
        'sol': 'Serial over LAN', 'sol_s': 'ipmitool sol activate', 'serie': 'VM network serial port',
        'serie_s': 'TCP on the ESXi host', 'aucune': 'No simulated BMC declared', 'ip': 'Dedicated IP', 'demarrage': 'one-time boot',
        'demarrage_s': 'VM boot order set, restored after POST', 'legende': 'kbmc simulator — not affiliated with the simulated vendors',
    },
}

STYLE = """
.k-fond{fill:var(--k-fond)}.k-boite{fill:var(--k-carte);stroke:var(--k-bord);stroke-width:1.2}
.k-zone{fill:none;stroke:var(--k-acc);stroke-width:1.4;stroke-dasharray:6 4}
.k-nom{fill:var(--k-texte);font:600 14px 'Noto Sans','DejaVu Sans',sans-serif}
.k-sous{fill:var(--k-doux);font:12px 'Noto Sans','DejaVu Sans',sans-serif}
.k-mono{fill:var(--k-texte);font:12px 'DejaVu Sans Mono',monospace}
.k-titre{fill:var(--k-texte);font:600 16px 'Noto Sans','DejaVu Sans',sans-serif}
.k-zt{fill:var(--k-acc);font:600 13px 'Noto Sans','DejaVu Sans',sans-serif}
.k-lien{stroke:var(--k-acc);stroke-width:1.6;fill:none}.k-lien2{stroke:var(--k-ok);stroke-width:1.6;fill:none}
.k-et{fill:var(--k-acc);font:12px 'Noto Sans','DejaVu Sans',sans-serif}
.k-on{fill:var(--k-ok)}.k-off{fill:var(--k-doux)}.k-ico{color:var(--k-acc)}
.k-tete{fill:var(--k-acc)}
"""
THEMES = {
    'clair': '--k-fond:#f3f5f7;--k-carte:#ffffff;--k-bord:#9fb1bc;--k-texte:#1b2a33;--k-doux:#3c4b54;--k-acc:#0f6f99;--k-ok:#2f7d10',
    'sombre': '--k-fond:#17242b;--k-carte:#21333b;--k-bord:#4f6874;--k-texte:#f2f6f8;--k-doux:#c8d5dc;--k-acc:#4aaed9;--k-ok:#7cc142',
}

ICO = {
    'admin': '<rect x="3" y="4" width="18" height="13" rx="2"/><path d="M8 21h8M12 17v4"/>',
    'outil': '<path d="M4 17l6-6M9 6l3-3 3 3-3 3zM14 14l6 6M3 21l3-1 1-3"/>',
    'appliance': '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 9h18M7 6.5h.01M10 6.5h.01"/>',
    'bmc': '<rect x="4" y="6" width="16" height="12" rx="1.5"/><path d="M8 10h8M8 14h5M2 9h2M2 15h2M20 9h2M20 15h2"/>',
    'hyp': '<rect x="3" y="4" width="18" height="16" rx="2"/><rect x="6.5" y="7.5" width="4.5" height="4" rx=".8"/>'
           '<rect x="13" y="7.5" width="4.5" height="4" rx=".8"/><rect x="6.5" y="13" width="4.5" height="4" rx=".8"/>'
           '<rect x="13" y="13" width="4.5" height="4" rx=".8"/>',
    'serveur': '<rect x="4" y="3.5" width="16" height="5" rx="1.2"/><rect x="4" y="9.5" width="16" height="5" rx="1.2"/>'
               '<rect x="4" y="15.5" width="16" height="5" rx="1.2"/><path d="M7 6h.01M7 12h.01M7 18h.01"/>',
    'vm': '<rect x="3" y="5" width="18" height="12" rx="1.5"/><path d="M8 21h8M12 17v4M7 9l3 2-3 2"/>',
    'disque': '<ellipse cx="12" cy="6" rx="7.5" ry="2.8"/><path d="M4.5 6v12c0 1.55 3.36 2.8 7.5 2.8s7.5-1.25 7.5-2.8V6"/>',
    'cd': '<circle cx="12" cy="12" r="8.5"/><circle cx="12" cy="12" r="2.2"/>',
    'ecran': '<rect x="3" y="4" width="18" height="12" rx="1.5"/><path d="M8 20h8M12 16v4"/>',
    'serie': '<path d="M4 8h16l-2 8H6z"/><path d="M8 11h.01M11 11h.01M14 11h.01M17 11h.01M9.5 13.5h.01M12.5 13.5h.01M15.5 13.5h.01"/>',
    'cache': '<path d="M4 7l8-4 8 4-8 4z"/><path d="M4 12l8 4 8-4M4 17l8 4 8-4"/>',
}


def _ico(nom, x, y, t=24):
    return (f'<svg class="k-ico" x="{x}" y="{y}" width="{t}" height="{t}" viewBox="0 0 24 24" fill="none" '
            f'stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">{ICO[nom]}</svg>')


def _t(x, y, t, cls, ancre='start'):
    return f'<text class="{cls}" x="{x:.0f}" y="{y:.0f}" text-anchor="{ancre}">{escape(str(t))}</text>'


# Largeur moyenne d'un caractère (px) par classe de texte, majorée : DejaVu Sans / Noto Sans 12 px ≈ 7 px,
# gras 14 px ≈ 9 px, DejaVu Sans Mono 12 px = 7,23 px. Sert à couper ou abréger un texte avant qu'il ne déborde ;
# tests/test_schemas.py mesure ensuite le rendu réel dans Chromium.
LARGEUR = {'k-nom': 9.0, 'k-sous': 7.2, 'k-mono': 7.3, 'k-et': 7.2, 'k-titre': 10.0, 'k-zt': 8.4}


def _ajuste(t: str, place: float, cls: str) -> str:
    """Texte abrégé (… au milieu) pour tenir dans `place` pixels."""
    n = max(4, int(place / LARGEUR[cls]))
    t = str(t)
    if len(t) <= n:
        return t
    g = (n - 1) // 2
    return t[:g] + '…' + t[len(t) - (n - 1 - g):]


def _coupe(t: str, n: int = 32) -> list[str]:
    lignes, cour = [], ''
    for m in t.split():
        if cour and len(cour) + 1 + len(m) > n:
            lignes.append(cour)
            cour = m
        else:
            cour = f'{cour} {m}'.strip()
    return lignes + ([cour] if cour else [])


class Plan:
    """Boîtes nommées d'un schéma et liens tracés de bord à bord (chaque lien touche ses deux boîtes)."""

    def __init__(self):
        self.boites: dict[str, tuple[float, float, float, float]] = {}
        self.s: list[str] = []

    def boite(self, bid, x, y, w, h, nom, sous='', icone=None, mono=''):
        self.boites[bid] = (x, y, w, h)
        s = [f'<rect class="k-boite" data-boite="{escape(bid)}" x="{x}" y="{y}" width="{w}" height="{h}" rx="4"/>']
        tx = x + 14
        if icone:
            s.append(_ico(icone, x + 12, y + 12))
            tx = x + 46
        place = x + w - 10 - tx
        s.append(_t(tx, y + 25, _ajuste(nom, place, 'k-nom'), 'k-nom'))
        yy = y + 43
        lignes = [sous] if isinstance(sous, str) else list(sous)
        mono = [mono] if isinstance(mono, str) else list(mono)
        for ligne in lignes:
            if ligne:
                s.append(_t(tx, yy, _ajuste(ligne, place, 'k-sous'), 'k-sous'))
                yy += 17
        for ligne in mono:
            if ligne:
                s.append(_t(tx, yy, _ajuste(ligne, place, 'k-mono'), 'k-mono'))
                yy += 17
        self.s.append(''.join(s))

    def zone(self, x, y, w, h, titre):
        self.s.append(f'<rect class="k-zone" x="{x}" y="{y}" width="{w}" height="{h}" rx="6"/>')
        self.s.append(_t(x + 16, y + 24, _ajuste(titre, w - 32, 'k-zt'), 'k-zt'))

    def _bord(self, bid, cote, f=0.5):
        x, y, w, h = self.boites[bid]
        return {'d': (x + w, y + h * f), 'g': (x, y + h * f), 'h': (x + w * f, y), 'b': (x + w * f, y + h)}[cote]

    def lien(self, de, vers, cd='d', cv='g', et='', cls='k-lien', fd=0.5, fv=0.5, dy=-6, par=()):
        """Lien de la boîte `de` (côté cd : d/g/h/b) à la boîte `vers` (côté cv), avec pointe d'arrivée ; `par` :
        points intermédiaires (coudes) pour contourner une boîte."""
        x1, y1 = self._bord(de, cd, fd)
        x2, y2 = self._bord(vers, cv, fv)
        pts = ''.join(f' L{x:.0f} {y:.0f}' for x, y in par)
        self.s.append(f'<path class="{cls}" data-de="{escape(de)}" data-vers="{escape(vers)}" '
                      f'd="M{x1:.0f} {y1:.0f}{pts} L{x2:.0f} {y2:.0f}" marker-end="url(#k-fl)"/>')
        if et:
            self.s.append(_t((x1 + x2) / 2, (y1 + y2) / 2 + dy, et, 'k-et', 'middle'))

    def texte(self, x, y, t, cls, ancre='start'):
        self.s.append(_t(x, y, t, cls, ancre))

    def brut(self, s):
        self.s.append(s)

    def __str__(self):
        return ''.join(self.s)


def _svg(w, h, corps, titre, theme):
    var = THEMES.get(theme)
    if var:
        racine = f':root,svg{{{var}}}'
    else:
        racine = (f'svg{{{THEMES["clair"]}}}@media (prefers-color-scheme: dark){{svg{{{THEMES["sombre"]}}}}}')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" '
            f'aria-label="{escape(titre)}"><style>{racine}{STYLE}</style>'
            '<defs><marker id="k-fl" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">'
            '<path class="k-tete" d="M0 0L10 5L0 10z"/></marker></defs>'
            f'<rect class="k-fond" x="0" y="0" width="{w}" height="{h}" rx="6"/>{_t(20, 30, titre, "k-titre")}'
            f'{corps}</svg>')


def exemple() -> dict:
    return {'appliance': {'nom': 'kbmc-01', 'ip': '192.0.2.10'},
            'hyperviseur': {'adresse': 'vcenter.lab.example', 'datastore': 'datastore1'},
            'bmcs': [{'id': 'srv-01', 'ip': '192.0.2.21', 'modele': 'PowerEdge R650', 'solution': 'iDRAC 9',
                      'vm': 'srv-01', 'hote': 'esxi-01.lab.example', 'alim': 'On', 'media': 'debian-13.iso'},
                     {'id': 'srv-02', 'ip': '192.0.2.22', 'modele': 'PowerEdge R760', 'solution': 'iDRAC 9',
                      'vm': 'srv-02', 'hote': 'esxi-01.lab.example', 'alim': 'Off', 'media': ''}]}


def architecture(d: dict, langue: str = 'fr', theme: str | None = None) -> str:
    L = TXT[langue]
    W, H = 1160, 540
    a, h = d['appliance'], d['hyperviseur']
    P = Plan()
    P.boite('admin', 20, 70, 230, 76, L['admin'], L['navigateur'], 'admin')
    P.boite('outils', 20, 300, 230, 96, L['outils'], _coupe(L['outils_s'], 26), 'outil')
    P.zone(300, 56, 470, 450, f"{L['appliance']} — {a['nom']}")
    P.boite('adm', 320, 96, 430, 64, L['adm_https'], '', 'appliance', f"https://{a['ip']}/")
    ips = ', '.join(b['ip'] for b in d['bmcs'][:4]) + (' …' if len(d['bmcs']) > 4 else '')
    sols = ', '.join(sorted({b['solution'] for b in d['bmcs']})) or '—'
    P.boite('bmcs', 320, 182, 430, 150, L['bmcs'], [sols, L['web'], L['ssh'], L['ipmi']], 'bmc', ips)
    P.boite('cache', 320, 372, 205, 72, L['cache'], L['telech'], 'cache')
    P.boite('base', 545, 372, 205, 72, L['base'], 'SQLite', 'disque')
    P.boite('hyp', 830, 150, 310, 76, L['hyp'], L['api'], 'hyp', h['adresse'])
    hotes = sorted({b['hote'] for b in d['bmcs']}) or ['—']
    y = 270
    for i, ho in enumerate(hotes[:2]):
        vms = [b for b in d['bmcs'] if b['hote'] == ho]
        hid = f'hote{i}'
        P.boite(hid, 830, y, 310, 60 + 20 * min(len(vms), 5), L['hote'], '', 'serveur', ho)
        for j, b in enumerate(vms[:5]):
            cls = 'k-on' if b['alim'] == 'On' else 'k-off'
            P.brut(f'<circle class="{cls}" cx="880" cy="{y + 68 + 20 * j}" r="5"/>')
            P.texte(892, y + 72 + 20 * j, _ajuste(f"{b['vm']} ({L['allumee'] if b['alim'] == 'On' else L['eteinte']})",
                                                  1130 - 892, 'k-mono'), 'k-mono')
        if i == 0:
            P.lien('hyp', hid, 'b', 'h')
        else:                                   # second hôte : lien coudé par la gauche, sans traverser le premier
            yh = y + 30
            P.lien('hyp', hid, 'g', 'g', fd=0.8, par=((812, 150 + 76 * 0.8), (812, yh)))
        y += 90 + 20 * min(len(vms), 5)
    P.lien('admin', 'adm', et='HTTPS')
    P.lien('outils', 'bmcs', fv=0.75, et='HTTPS · SSH · IPMI', dy=-10)
    P.lien('bmcs', 'hyp', fd=0.25, fv=0.5, et='vSphere', dy=-10)
    P.lien('bmcs', 'cache', 'b', 'h', fd=0.24)
    P.lien('bmcs', 'base', 'b', 'h', fd=0.76)
    P.texte(20, H - 16, L['legende'], 'k-sous')
    return _svg(W, H, str(P), L['titre_arch'], theme)


def liaisons(d: dict, langue: str = 'fr', theme: str | None = None) -> str:
    """Une ligne par BMC simulée, dans l'ordre du titre : BMC simulée → IP dédiée → VM → hyperviseur (hôte)."""
    L = TXT[langue]
    bmcs = d['bmcs'][:12]
    W = 1160
    H = 90 + max(1, len(bmcs)) * 92 + 30
    P = Plan()
    if not bmcs:
        P.texte(W / 2, 110, L['aucune'], 'k-nom', 'middle')
    for i, b in enumerate(bmcs):
        y = 60 + i * 92
        etat = L['allumee'] if b['alim'] == 'On' else L['eteinte']
        P.boite(f'bmc{i}', 20, y, 300, 72, f"{b['solution']} — {b['id']}", b['modele'], 'bmc')
        P.boite(f'ip{i}', 390, y, 200, 72, L['ip'], '443 · 22 · 623/udp', 'outil', b['ip'])
        P.boite(f'vm{i}', 660, y, 230, 72, L['vm'], etat, 'vm', b['vm'])
        P.boite(f'hote{i}', 960, y, 180, 72, L['hote'], '', 'serveur', b['hote'])
        P.brut(f'<circle class="{"k-on" if b["alim"] == "On" else "k-off"}" cx="{660 + 230 - 14}" cy="{y + 14}" r="6"/>')
        P.lien(f'bmc{i}', f'ip{i}')
        P.lien(f'ip{i}', f'vm{i}', et='vSphere', dy=-8)
        P.lien(f'vm{i}', f'hote{i}')
    P.texte(20, H - 14, L['legende'], 'k-sous')
    return _svg(W, H, str(P), L['titre_liens'], theme)


def flux(d: dict, langue: str = 'fr', theme: str | None = None) -> str:
    L = TXT[langue]
    W, H = 1160, 520
    ds = d['hyperviseur'].get('datastore') or 'datastore'
    b = (d['bmcs'] or [{'id': 'bmc', 'ip': '—', 'vm': 'vm', 'hote': 'esxi', 'media': ''}])[0]
    P = Plan()
    P.boite('source', 20, 60, 230, 92, L['source'], L['source_s'], 'cd', b.get('media') or '')
    P.boite('cache', 310, 60, 230, 92, L['cache'], L['telech'], 'cache')
    P.boite('ds', 600, 60, 240, 92, L['ds'], L['depot'], 'disque', [f'[{ds}]', 'kbmc-media/'])
    P.boite('lecteur', 900, 60, 240, 92, L['lecteur'], L['monte'], 'vm', b['vm'])
    P.lien('source', 'cache')
    P.lien('cache', 'ds')
    P.lien('ds', 'lecteur')
    P.boite('boot', 900, 186, 240, 92, L['demarrage'], _coupe(L['demarrage_s'], 24), 'serveur')
    P.lien('lecteur', 'boot', 'b', 'h')
    P.boite('console', 20, 310, 230, 76, L['console'], L['console_s'], 'ecran')
    P.boite('relais', 310, 310, 230, 76, f"BMC {b['id']}", L['relais'], 'bmc', f"wss://{b['ip']}/")
    P.boite('webmks', 600, 310, 240, 76, L['webmks'], L['webmks_s'], 'serveur', b['hote'])
    P.boite('vmc', 900, 310, 240, 76, L['vm'], '', 'vm', b['vm'])
    P.lien('console', 'relais', et='wss')
    P.lien('relais', 'webmks', et='wss')
    P.lien('webmks', 'vmc', et='RFB')
    P.boite('sol', 20, 410, 230, 76, L['sol'], L['sol_s'], 'outil')
    P.boite('rmcp', 310, 410, 230, 76, f"BMC {b['id']}", 'RMCP+ 623/udp', 'bmc')
    P.boite('serie', 600, 410, 240, 76, L['serie'], L['serie_s'], 'serie')
    P.boite('tty', 900, 410, 240, 76, 'ttyS0', '', 'vm', b['vm'])
    P.lien('sol', 'rmcp', et='UDP', cls='k-lien2')
    P.lien('rmcp', 'serie', et='TCP', cls='k-lien2')
    P.lien('serie', 'tty', cls='k-lien2')
    return _svg(W, H, str(P), L['titre_flux'], theme)


def tous(d: dict, langue: str = 'fr', theme: str | None = None) -> dict:
    return {'architecture': architecture(d, langue, theme), 'liaisons': liaisons(d, langue, theme),
            'flux': flux(d, langue, theme)}
