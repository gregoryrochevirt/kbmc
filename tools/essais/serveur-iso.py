#!/usr/bin/env python3
"""Serveur HTTP d'essai : publie en lecture seule les ISO d'un datastore vSphere (flux depuis /folder du vCenter),
pour servir de « partage HTTP » au média virtuel sans copie locale.

  KBMC_VC_HOST, KBMC_VC_USER, KBMC_VC_PASSWORD : accès vCenter (fichier .local/vc.env, hors dépôt)
  python3 tools/essais/serveur-iso.py --port 8780 --datacenter Datacenter --datastore iso-datastore --racine iso

URL publiée : http://<poste>:8780/<chemin sous la racine>, ex. /linux/debian-13.7.0-amd64-netinst.iso
"""
import argparse
import base64
import http.server
import os
import socketserver
import ssl
import urllib.parse
import urllib.request

ap = argparse.ArgumentParser()
ap.add_argument('--port', type=int, default=8780)
ap.add_argument('--ecoute', default='0.0.0.0')
ap.add_argument('--datacenter', default='Datacenter')
ap.add_argument('--datastore', required=True)
ap.add_argument('--racine', default='')
a = ap.parse_args()
VC = os.environ['KBMC_VC_HOST']
AUTH = 'Basic ' + base64.b64encode(f"{os.environ['KBMC_VC_USER']}:{os.environ['KBMC_VC_PASSWORD']}".encode()).decode()
CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE


def url_vc(chemin: str) -> str:
    rel = '/'.join(x for x in (a.racine.strip('/'), chemin.lstrip('/')) if x)
    if '..' in rel.split('/'):
        raise ValueError('chemin refusé')
    return (f'https://{VC}/folder/{urllib.parse.quote(rel)}?dcPath={urllib.parse.quote(a.datacenter)}'
            f'&dsName={urllib.parse.quote(a.datastore)}')


class H(http.server.BaseHTTPRequestHandler):
    def _amont(self, methode):
        try:
            u = url_vc(urllib.parse.unquote(urllib.parse.urlparse(self.path).path))
        except ValueError:
            self.send_error(403)
            return None
        rq = urllib.request.Request(u, method=methode, headers={'Authorization': AUTH})
        if self.headers.get('Range'):
            rq.add_header('Range', self.headers['Range'])
        try:
            return urllib.request.urlopen(rq, context=CTX, timeout=60)
        except urllib.error.HTTPError as e:
            self.send_error(e.code)
            return None

    def do_HEAD(self):
        r = self._amont('GET')
        if r is None:
            return
        self.send_response(r.status)
        for k in ('Content-Length', 'Content-Range', 'Accept-Ranges'):
            if r.headers.get(k):
                self.send_header(k, r.headers[k])
        self.send_header('Content-Type', 'application/octet-stream')
        self.end_headers()
        r.close()

    def do_GET(self):
        r = self._amont('GET')
        if r is None:
            return
        self.send_response(r.status)
        for k in ('Content-Length', 'Content-Range', 'Accept-Ranges'):
            if r.headers.get(k):
                self.send_header(k, r.headers[k])
        self.send_header('Content-Type', 'application/octet-stream')
        self.end_headers()
        try:
            while True:
                b = r.read(1 << 20)
                if not b:
                    break
                self.wfile.write(b)
        except (BrokenPipeError, ConnectionResetError):
            pass
        finally:
            r.close()


class S(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True


S((a.ecoute, a.port), H).serve_forever()
