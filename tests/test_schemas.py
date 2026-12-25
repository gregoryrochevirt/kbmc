"""Schémas SVG (kbmc/schemas.py) : chaque lien part du bord d'une boîte et arrive sur le bord d'une boîte (celles
qu'il nomme : data-de / data-vers), et chaque texte tient dans sa boîte avec une marge, en français et en anglais
(mesure réelle par Chromium quand Playwright est installé). Mêmes contrôles pour les schémas de la page Ports (un par
mode de déploiement), dont chaque lien porte la classe k-tcp ou k-udp."""
import re
import xml.etree.ElementTree as ET

import pytest

from kbmc import schemas

NS = '{http://www.w3.org/2000/svg}'
TOL = 1.0
MARGE = 4.0


def donnees_longues():
    """Exemple aux valeurs longues (datastore, noms de VM longs, toutes les solutions)."""
    d = schemas.exemple()
    d['hyperviseur']['datastore'] = 'datastore-ssd-raid5-capacite-10to'
    d['bmcs'][0]['media'] = 'debian-13.7.0-amd64-netinst-avec-un-nom-tres-long.iso'
    d['bmcs'][1]['vm'] = 'lab_kbmc-serveur-avec-un-nom-tres-long-02a'
    d['bmcs'].append({'id': 'srv-03-nom-long', 'ip': '192.0.2.123', 'modele': 'ThinkSystem SR650 V3 (7D76)',
                      'solution': 'Lenovo XClarity Controller 2', 'vm': 'lab_kbmc-srv-03a',
                      'hote': 'esxi-02.un-domaine-assez-long.example', 'alim': 'On', 'media': ''})
    return d


CAS = [(n, lg, d) for n in ('architecture', 'liaisons', 'flux') for lg in ('fr', 'en')
       for d in ('exemple', 'longues')] + \
      [(f'ports-{m}', lg, 'exemple') for m in ('alias', 'vlan', 'pare-feu') for lg in ('fr', 'en')]


def rendu(nom, langue, jeu):
    if nom.startswith('ports-'):
        from kbmc import ports
        return ports.schema(nom[6:], langue, 'clair')
    d = schemas.exemple() if jeu == 'exemple' else donnees_longues()
    return getattr(schemas, nom)(d, langue, 'clair')


def extremites(d):
    p = [tuple(map(float, m)) for m in re.findall(r'[ML](-?[\d.]+) (-?[\d.]+)', d)]
    return p[0], p[-1]


def sur_bord(p, r):
    x, y = p
    x0, y0, w, h = r
    x1, y1 = x0 + w, y0 + h
    dedans = x0 - TOL <= x <= x1 + TOL and y0 - TOL <= y <= y1 + TOL
    return dedans and (min(abs(x - x0), abs(x - x1)) <= TOL or min(abs(y - y0), abs(y - y1)) <= TOL)


@pytest.mark.parametrize('nom,langue,jeu', CAS)
def test_liens_relies_aux_deux_bouts(nom, langue, jeu):
    s = ET.fromstring(rendu(nom, langue, jeu))
    boites = {e.get('data-boite'): tuple(float(e.get(k)) for k in ('x', 'y', 'width', 'height'))
              for e in s.iter(NS + 'rect') if e.get('data-boite')}
    liens = [e for e in s.iter(NS + 'path') if 'k-lien' in (e.get('class') or '')]
    assert liens, 'aucun lien'
    for e in liens:
        de, vers = e.get('data-de'), e.get('data-vers')
        assert de in boites and vers in boites, (de, vers)
        a, b = extremites(e.get('d'))
        assert sur_bord(a, boites[de]), f'{nom} : départ {a} hors du bord de « {de} »'
        assert sur_bord(b, boites[vers]), f'{nom} : arrivée {b} hors du bord de « {vers} »'
        assert e.get('marker-end') == 'url(#k-fl)'
        if nom.startswith('ports-'):
            assert ('k-tcp' in e.get('class')) != ('k-udp' in e.get('class')), e.get('class')
    # aucune boîte isolée : chaque boîte touche au moins un lien
    reliees = {e.get('data-de') for e in liens} | {e.get('data-vers') for e in liens}
    isolees = set(boites) - reliees
    assert not isolees, f'{nom} : boîtes reliées à rien : {sorted(isolees)}'


def test_liaisons_dans_l_ordre_du_titre():
    s = ET.fromstring(schemas.liaisons(schemas.exemple(), 'fr', 'clair'))
    x = {e.get('data-boite'): float(e.get('x')) for e in s.iter(NS + 'rect') if e.get('data-boite')}
    assert x['bmc0'] < x['ip0'] < x['vm0'] < x['hote0']
    assert 'BMC simulée ↔ IP dédiée ↔ VM ↔ hyperviseur' in schemas.TXT['fr']['titre_liens']


MESURE_JS = """() => {
  const svg = document.querySelector('svg');
  const cadres = [...svg.querySelectorAll('rect[data-boite]')].map(e => ({ id: e.dataset.boite,
    x: +e.getAttribute('x'), y: +e.getAttribute('y'), w: +e.getAttribute('width'), h: +e.getAttribute('height') }));
  const out = [];
  for (const t of svg.querySelectorAll(':scope > text')) {
    const b = t.getBBox(), ax = +t.getAttribute('x'), ay = +t.getAttribute('y');
    const c = cadres.filter(r => ax >= r.x && ax <= r.x + r.w && ay >= r.y && ay <= r.y + r.h)
      .sort((a, z) => a.w * a.h - z.w * z.h)[0];
    if (c) out.push({ texte: t.textContent, boite: c.id, b: [b.x, b.y, b.x + b.width, b.y + b.height],
                      r: [c.x, c.y, c.x + c.w, c.y + c.h] });
  }
  return out;
}"""


@pytest.fixture(scope='module')
def navigateur():
    sp = pytest.importorskip('playwright.sync_api')
    with sp.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception as e:  # noqa: BLE001 — Chromium absent du poste
            pytest.skip(f'Chromium indisponible : {e}')
        yield b
        b.close()


@pytest.mark.parametrize('nom,langue,jeu', CAS)
def test_textes_dans_leur_boite(navigateur, nom, langue, jeu):
    pg = navigateur.new_page()
    pg.set_content(f'<!DOCTYPE html><html lang="{langue}"><body>{rendu(nom, langue, jeu)}</body></html>')
    m = pg.evaluate(MESURE_JS)
    pg.close()
    assert len(m) > 8
    defauts = [f"« {x['texte']} » {[round(v) for v in x['b']]} déborde de {x['boite']} {x['r']}" for x in m
               if x['b'][0] < x['r'][0] + MARGE or x['b'][2] > x['r'][2] - MARGE
               or x['b'][1] < x['r'][1] + 2 or x['b'][3] > x['r'][3] - 2]
    assert not defauts, '\n'.join(defauts)
