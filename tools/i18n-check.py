#!/usr/bin/env python3
"""Contrôle de la traduction des interfaces de kbmc (français / anglais).

Vérifie, sans navigateur :
  1. interfaces des BMC simulées (kbmc/static/{dell,ilo,xcc,imm2} et les fichiers communs qu'elles chargent :
     noyau.js, console.js, console.html) — textes source en anglais : chaque texte affiché (littéral JS, partie fixe
     d'un gabarit, texte ou attribut title/alt/placeholder/aria-label du HTML, premier argument de t()) a sa
     traduction dans kbmc/static/commun/fr.json ou dans le fr.json de l'interface ;
  2. interface d'administration (kbmc/static/admin/app.js) — dictionnaire T : mêmes clés en français et en anglais,
     toute clé appelée par t('…') définie, aucun texte affiché en dur hors du dictionnaire ;
  3. messages de l'appliance (kbmc/*.py) — chaque message d'erreur rédigé en français a sa version anglaise dans
     kbmc/messages.py ;
  4. schémas (kbmc/schemas.py) — mêmes libellés en français et en anglais ;
  5. sélecteurs communs (kbmc/static/commun/prefs.js) — mêmes libellés dans les deux langues.
Les réponses Redfish, racadm et IPMI restent en anglais (comme sur le matériel) et ne sont pas contrôlées ici.

Usage : python3 tools/i18n-check.py          liste les manques (code retour 1 s'il en reste)
        python3 tools/i18n-check.py --json   textes des interfaces BMC sans traduction, par interface, en JSON
"""
from __future__ import annotations

import ast
import html
import json
import re
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))
STATIC = RACINE / 'kbmc' / 'static'

# Textes affichés tels quels dans les deux langues : marques, sigles, unités, noms de protocoles et d'objets
# Redfish / iDRAC qui gardent leur nom anglais dans une interface française.
IDENTIQUES = {
    'Simulateur kbmc', 'kbmc', 'Dell', 'HPE', 'Lenovo', 'iLO', 'XCC', 'IMM', 'IMM2', 'URI', 'UUID', 'HTML5', 'BMC', 'UID', 'LED', 'NMI', 'iDRAC', 'iDRAC 9', 'Integrated Remote Access Controller 9', 'Redfish', 'IPMI', 'SSH',
    'Telnet', 'SNMP', 'HTTPS', 'PXE', 'BIOS', 'UEFI', 'CPU', 'MAC', 'IPv4', 'DNS', 'SOL', 'TOTP', 'PEM', 'Service Tag',
    'Ctrl-Alt-Del', 'F2', 'F10', 'F11', 'F12', 'Esc', 'ON', 'OFF', 'Mb/s', 'MHz', 'MT/s', 'GB', 'MB', 'KB', 'TB', 'B',
    'ID', 'Login', 'Socket', 'Port', 'Notes', 'Plug-in Type', 'Boot', 'Power', 'Message ID', 'Job', 'Type',
    'Entitlement ID', 'SHA-256 Fingerprint', 'Description', 'Total', 'Version', 'Mode', 'FR', 'EN', 'Auto',
    'kbmc — simulated BMC', 'Virtual Console — kbmc', 'Integrated Remote Access Controller 9 ',
}
# valeurs Redfish passées en paramètre (data-reset, data-boot, value) : jamais affichées comme texte
CODES_REDFISH = {'ColdBoot', 'Press', 'PressAndHold', 'Lit', 'AuditLog', 'PlatformLog', 'nav.menu .menu-deroulant', 'BiosSetup', 'GracefulRestart', 'PushPowerButton', 'Utilities', 'Usb', 'Setup', 'Nmi', 'ForceOff', 'ForceRestart', 'GracefulShutdown', 'PowerCycle', 'Hdd', 'Pxe', 'Cd',
                 'Once', 'Continuous', 'ReadOnly', 'LinkUp', 'Administrator', 'Operator', 'None', 'On', 'Off'}
# noms de produits et de modèles (données de l'assistant), identiques dans les deux langues
PRODUIT = re.compile(r'^(PowerEdge|Dell|HPE|Lenovo|ProLiant|ThinkSystem) ')
# littéraux sans espace ni majuscule initiale : pris pour du code (classes CSS, clés, routes)
CODE = re.compile(r'^[\w.\-:/#?=&%+*@!$\[\]{}()<>,;|^~\\\'"]*$')
ATTRS = ('title', 'alt', 'placeholder', 'aria-label')


def litteraux(src: str):
    """Littéraux de chaîne d'un source JS (commentaires et expressions régulières sautés). Gabarits `…${x}…` :
    parties fixes seulement, chacune avec son contexte (balise HTML ouverte ou non)."""
    i, n, out = 0, len(src), []
    dernier = ''
    while i < n:
        c = src[i]
        if c in ' \t\r\n':
            i += 1
            continue
        if src.startswith('//', i):
            i = src.find('\n', i)
            i = n if i < 0 else i
            continue
        if src.startswith('/*', i):
            j = src.find('*/', i + 2)
            i = n if j < 0 else j + 2
            continue
        if c in '\'"`':
            j, buf, parts = i + 1, [], []
            while j < n and src[j] != c:
                if src[j] == '\\' and j + 1 < n:
                    e = src[j + 1]
                    buf.append({'n': '\n', 't': '\t'}.get(e, e))
                    j += 2
                    continue
                if c == '`' and src.startswith('${', j):
                    parts.append(''.join(buf)); buf = []
                    prof, j = 1, j + 2
                    while j < n and prof:
                        if src[j] in '\'"`':          # chaîne imbriquée dans l'expression : relevée à part
                            k = j + 1
                            while k < n and src[k] != src[j]:
                                k += 2 if src[k] == '\\' else 1
                            out.extend(litteraux(src[j:k + 1]))
                            j = k + 1
                            continue
                        prof += {'{': 1, '}': -1}.get(src[j], 0)
                        j += 1
                    parts.append('\x00')               # marque d'une valeur insérée
                    continue
                buf.append(src[j])
                j += 1
            parts.append(''.join(buf))
            out.append(''.join(parts))
            i = j + 1
            dernier = 'x'
            continue
        if c == '/' and (dernier in '' '(,=:[!&|?{};+-*%<>~^' or re.search(r'(return|typeof|case)\s*$', src[max(0, i - 8):i])):
            j, cls = i + 1, False
            while j < n and src[j] != '\n':
                if src[j] == '\\':
                    j += 2
                    continue
                if src[j] == '[':
                    cls = True
                elif src[j] == ']':
                    cls = False
                elif src[j] == '/' and not cls:
                    break
                j += 1
            i = j + 1
            while i < n and src[i].isalpha():
                i += 1
            dernier = 'x'
            continue
        dernier = c if not (c.isalnum() or c in '_$') else 'x'
        i += 1
    return out


def textes_html(fragment: str) -> list[str]:
    """Textes d'un fragment HTML (ou d'un littéral simple) : nœuds texte et attributs affichés ; parties marquées
    data-brut (données, marques) exclues. Une valeur insérée (\\x00) coupe le texte : chaque morceau est relevé."""
    if '<' not in fragment and '>' not in fragment:
        return [x for x in fragment.split('\x00')]
    out = []
    # attributs affichés
    for a in ATTRS:
        out += [v for v in re.findall(rf'\b{a}="([^"]*)"', fragment)]
    sans_brut = re.sub(r'<(\w+)[^>]*\bdata-brut\b[^>]*>.*?</\1>', '', fragment, flags=re.S)
    for m in re.findall(r'>([^<>]*)<', '>' + sans_brut + '<'):
        out += m.split('\x00')
    return out


def affiche(s: str) -> bool:
    t = html.unescape(s).strip()
    if len(t) < 2 or not re.search(r'[A-Za-zÀ-ÿ]{2}', t):
        return False
    if t in IDENTIQUES or t in CODES_REDFISH or PRODUIT.match(t) or re.fullmatch(r'[A-Za-z]+Priv', t):
        return False
    if re.match(r'^(https?:|/|#|\.|--|\$\{|[a-z][\w-]*:)', t):
        return False
    if CODE.match(t):
        return bool(re.fullmatch(r"[A-Z][a-z]{2,}[A-Za-z]*", t))
    return True


UIS = ('dell', 'ilo', 'xcc', 'imm2')
COMMUN = ('noyau.js', 'console.js', 'i18n.js', 'console.html')
FAMILLE_UI = {'dell': 'dell', 'ilo': 'hpe', 'xcc': 'lenovo', 'imm2': 'lenovo'}


def releve_fichier(f: Path, vus: dict, nom: str):
    src = f.read_text(encoding='utf-8')
    if f.suffix == '.html':
        corps = re.sub(r'<(script|style|title)\b.*?</\1>', '', src, flags=re.S)
        for x in textes_html(corps):
            if affiche(x):
                vus.setdefault(html.unescape(' '.join(x.split())), set()).add(nom)
        return
    # arguments de t() : toujours des textes affichés
    for m in re.finditer(r"\bt\('((?:[^'\\]|\\.)*)'", src):
        vus.setdefault(m.group(1).replace("\\'", "'"), set()).add(nom)
    for lit in litteraux(src):
        if lit.startswith(('/redfish', '/kbmc', '/static', 'IDRAC.', 'Base.')):
            continue
        for x in textes_html(lit):
            if affiche(x):
                vus.setdefault(html.unescape(x).strip(), set()).add(nom)
    m = re.search(r'ETAPES_MEDIA = \{([^}]*)\}', src)
    if m:
        for v in re.findall(r"'([^']+)'", m.group(1))[1::2]:
            vus.setdefault(v, set()).add(nom)


def releve_bmc(ui: str) -> dict[str, set[str]]:
    """Textes affichés par l'interface `ui` (ses fichiers et les fichiers communs qu'elle charge)."""
    import importlib
    vus: dict[str, set[str]] = {}
    for f in sorted((STATIC / ui).glob('*.js')) + sorted((STATIC / ui).glob('*.html')):
        releve_fichier(f, vus, f'{ui}/{f.name}')
    for n in COMMUN:
        if n == 'noyau.js' and ui == 'dell':
            continue
        releve_fichier(STATIC / 'commun' / n, vus, f'commun/{n}')
    # libellés venus du registre BIOS de la famille (affichés par t() dans les pages BIOS)
    fam = importlib.import_module(f'kbmc.personas.{FAMILLE_UI[ui]}')
    if ui != 'imm2':
        for r in fam.BIOS_REGISTRE.values():
            vus.setdefault(r['nom'], set()).add(f'personas/{FAMILLE_UI[ui]}.py')
        for g in getattr(fam, 'GROUPES_BIOS', {}).values():
            vus.setdefault(g, set()).add(f'personas/{FAMILLE_UI[ui]}.py')
    for v in ('Enabled', 'Disabled', 'On', 'Off', 'Last'):
        vus.setdefault(v, set()).add('valeurs BIOS')
    return vus


def dictionnaire(ui: str) -> dict:
    d = json.loads((STATIC / 'commun' / 'fr.json').read_text(encoding='utf-8'))
    f = STATIC / ui / 'fr.json'
    if f.exists():
        d.update(json.loads(f.read_text(encoding='utf-8')))
    return d


def controle_bmc(erreurs: list[str], manques: dict):
    for ui in UIS:
        fr = dictionnaire(ui)
        for s, f in sorted(releve_bmc(ui).items()):
            if s not in fr:
                manques.setdefault(ui, {})[s] = sorted(f)
                erreurs.append(f'BMC {",".join(sorted(f))} : sans traduction : {s!r}')
        for k, v in fr.items():
            if re.findall(r'\{\d\}', k) and sorted(re.findall(r'\{\d\}', k)) != sorted(re.findall(r'\{\d\}', v)):
                erreurs.append(f'BMC {ui}/fr.json : variables différentes : {k!r} → {v!r}')


def dico_js(src: str, nom: str) -> dict:
    """Dictionnaire T = { fr: {…}, en: {…} } d'admin/app.js, lu sans l'exécuter."""
    m = re.search(r'const T = \{(.*?)\n\};', src, re.S)
    corps = m.group(1)
    out = {}
    for lg in ('fr', 'en'):
        b = re.search(rf'\n  {lg}: \{{(.*?)\n  \}},', corps, re.S).group(1)
        out[lg] = {k: v for k, v in re.findall(r"(\w+): '((?:[^'\\]|\\.)*)'", b)}
    return out


def controle_admin(erreurs: list[str]):
    f = STATIC / 'admin' / 'app.js'
    src = f.read_text(encoding='utf-8')
    T = dico_js(src, f.name)
    for a, b in (('fr', 'en'), ('en', 'fr')):
        for k in sorted(set(T[a]) - set(T[b])):
            erreurs.append(f'admin : clé {k!r} présente en {a}, absente en {b}')
    appels = set(re.findall(r"\bt\('(\w+)'\)", src)) | {f'media_{x}' for x in ('telechargement', 'depot', 'montage', 'erreur')}
    for k in sorted(appels - set(T['fr'])):
        erreurs.append(f'admin : t({k!r}) sans entrée dans le dictionnaire')
    # textes en dur hors du dictionnaire
    hors = src[:src.index('const T = {')] + src[src.index('\nconst t = '):]
    for lit in litteraux(hors):
        for x in textes_html(lit):
            t = html.unescape(x).strip()
            if affiche(x) and not PRODUIT.match(t) and t not in ('Administration', 'Off') \
                    and not re.fullmatch(r'[A-Z]{2,}|kbmc.*|iDRAC 9|ESXi|—|…|— vCenter|\).*', t) and '${' not in t and '\x00' not in x:
                erreurs.append(f'admin : texte en dur : {t!r}')


FRANCAIS = re.compile(r"[àâçéèêëîïôûùüœ]|\b(le|la|les|du|des|une?|est|pas|sans|avec|pour|absent|introuvable|invalide|attendue?|"
                      r"requis|refusés?|faux|inconnue?|double|injoignable|impossible)\b", re.I)


def controle_messages(erreurs: list[str]):
    from kbmc.messages import traduire
    for f in sorted((RACINE / 'kbmc').rglob('*.py')):
        if f.name == 'messages.py':
            continue
        arbre = ast.parse(f.read_text(encoding='utf-8'))
        for n in ast.walk(arbre):
            if not isinstance(n, ast.Call):
                continue
            nom = getattr(n.func, 'id', None) or getattr(n.func, 'attr', None) or ''
            if not (nom in ('Refus', 'ValueError', 'ConfigError') or nom.startswith('Erreur')):
                continue
            for a in n.args:
                if isinstance(a, ast.Constant) and isinstance(a.value, str):
                    s = a.value
                elif isinstance(a, ast.JoinedStr):
                    s = ''.join(v.value if isinstance(v, ast.Constant) else 'X' for v in a.values)
                elif isinstance(a, ast.BinOp):
                    s = ''.join(v.value if isinstance(v, ast.Constant) and isinstance(v.value, str) else 'X'
                                for v in ast.walk(a) if isinstance(v, (ast.Constant, ast.Call, ast.Name)) and not isinstance(v, ast.Name))
                else:
                    continue
                if FRANCAIS.search(s) and traduire(s, 'en') == s:
                    erreurs.append(f'messages {f.name}:{n.lineno} : sans version anglaise : {s!r}')
    for s in ('déjà attribuée à une autre BMC', 'répond déjà sur le réseau (ping ou ARP)'):
        if traduire(s, 'en') == s:
            erreurs.append(f'messages : sans version anglaise : {s!r}')


def controle_schemas(erreurs: list[str]):
    from kbmc import schemas
    for a, b in (('fr', 'en'), ('en', 'fr')):
        for k in sorted(set(schemas.TXT[a]) - set(schemas.TXT[b])):
            erreurs.append(f'schémas : libellé {k!r} présent en {a}, absent en {b}')


def controle_prefs(erreurs: list[str]):
    src = (STATIC / 'commun' / 'prefs.js').read_text(encoding='utf-8')
    fr = set(re.findall(r'(\w+):', re.search(r'fr: \{([^}]*)\}', src).group(1)))
    en = set(re.findall(r'(\w+):', re.search(r'en: \{([^}]*)\}', src).group(1)))
    if fr != en:
        erreurs.append(f'prefs.js : libellés différents : {sorted(fr ^ en)}')


def main() -> int:
    erreurs: list[str] = []
    manques: dict = {}
    controle_bmc(erreurs, manques)
    controle_admin(erreurs)
    controle_messages(erreurs)
    controle_schemas(erreurs)
    controle_prefs(erreurs)
    if '--json' in sys.argv:
        print(json.dumps({ui: {k: '' for k in m} for ui, m in manques.items()}, ensure_ascii=False, indent=1))
        return 1 if manques else 0
    for e in erreurs:
        print(e)
    print(f'{len(erreurs)} manque(s)', file=sys.stderr)
    return 1 if erreurs else 0


if __name__ == '__main__':
    sys.exit(main())
