#!/usr/bin/env python3
"""Local nginx-like test server for the opsroom.live dist build.

Mimics the real routing that matters for the website tests:
- static files from dist/
- prerendered route folders (e.g. /features -> dist/features/index.html)
- /pro and /pro/ -> dist/index.html (SPA, page gated in JS by /api/pro-page.json)
- /api/pro-page.json -> PRO_ON env (true/false), written fresh per request
- /api/stripe/status -> STRIPE_ON env
- /api/update.json -> 0.25.1
- /api/voice/try -> optional live proxy when VOICE_PROXY=1, else 503 so the client
  exercises its saved-clip fallback
- /api/stripe/checkout -> 503 checkout_closed (never creates a session)
No writes except an access log on stdout.
"""
import json
import os
import sys
import urllib.request
import urllib.error
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[4]
DIST = ROOT / 'dist'
PORT = int(os.environ.get('PORT', '4173'))
PRO_ON = os.environ.get('PRO_ON', 'false').lower() == 'true'
STRIPE_ON = os.environ.get('STRIPE_ON', 'false').lower() == 'true'
VOICE_PROXY = os.environ.get('VOICE_PROXY', '0') == '1'

MIME = {
    '.html': 'text/html; charset=utf-8',
    '.js': 'application/javascript; charset=utf-8',
    '.mjs': 'application/javascript; charset=utf-8',
    '.css': 'text/css; charset=utf-8',
    '.json': 'application/json; charset=utf-8',
    '.webp': 'image/webp',
    '.png': 'image/png',
    '.jpg': 'image/jpeg',
    '.svg': 'image/svg+xml',
    '.mp3': 'audio/mpeg',
    '.wav': 'audio/wav',
    '.ico': 'image/x-icon',
    '.xml': 'application/xml; charset=utf-8',
    '.txt': 'text/plain; charset=utf-8',
    '.woff2': 'font/woff2',
}


class Handler(BaseHTTPRequestHandler):
    server_version = 'opsroom-test/1.0'

    def log_message(self, fmt, *args):
        sys.stderr.write('%s\n' % (fmt % args))

    def _send(self, code, body, ctype='application/json', head=False, extra=None):
        if isinstance(body, str):
            body = body.encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if not head:
            self.wfile.write(body)

    def _json(self, obj, code=200, head=False):
        self._send(code, json.dumps(obj), 'application/json', head=head)

    def _api(self, path, head=False):
        if path == '/api/pro-page.json':
            return self._json({'enabled': PRO_ON}, head=head)
        if path == '/api/stripe/status':
            return self._json({
                'ok': True, 'enabled': STRIPE_ON, 'sales_open': STRIPE_ON,
                'mode': 'test', 'price': '24.99 EUR',
            }, head=head)
        if path == '/api/update.json':
            return self._json({
                'ok': True, 'version': '0.25.1', 'latest_version': '0.25.1',
                'download_url': '/downloads/OPS_ROOM_v0_25_1_Public_Windows_x64.zip',
            }, head=head)
        if path == '/api/vatsim/stats':
            return self._json({'ok': True, 'pilots': 100, 'controllers': 10}, head=head)
        if path == '/api/public/releases':
            return self._json({'ok': True, 'releases': []}, head=head)
        if path == '/api/analytics/record':
            return self._json({'ok': True}, head=head)
        if path == '/api/community/live':
            return self._json({'ok': True, 'flights': []}, head=head)
        if path == '/api/community/leaderboard':
            return self._json({'ok': True, 'leaderboard': [], 'period': 'alltime'}, head=head)
        if path == '/api/v1/flightsim/stats':
            return self._json({'ok': True, 'flights': 0, 'pilots': 0}, head=head)
        if path == '/api/stripe/checkout':
            return self._json({'ok': False, 'error': 'checkout_closed'}, 503, head=head)
        if path == '/api/voice/try':
            if VOICE_PROXY:
                try:
                    length = int(self.headers.get('Content-Length') or 0)
                    body = self.rfile.read(length) if length else b'{}'
                    req = urllib.request.Request(
                        'https://opsroom.live/api/voice/try', data=body, method='POST',
                        headers={'Content-Type': 'application/json', 'Accept': 'audio/wav, application/json'},
                    )
                    with urllib.request.urlopen(req, timeout=20) as resp:
                        data = resp.read()
                        ct = resp.headers.get('Content-Type', 'application/octet-stream')
                        extra = {}
                        for h in ('x-voice-cache',):
                            if resp.headers.get(h):
                                extra['X-Voice-Cache'] = resp.headers.get(h)
                        return self._send(resp.status, data, ct, head=head, extra=extra)
                except urllib.error.HTTPError as e:
                    data = e.read()
                    return self._send(e.code, data, e.headers.get('Content-Type', 'application/json'), head=head)
                except Exception as e:
                    return self._json({'ok': False, 'error': 'unavailable', 'detail': str(e)[:80]}, 503, head=head)
            return self._json({'ok': False, 'error': 'unavailable'}, 503, head=head)
        return self._json({'ok': False, 'error': 'not_found'}, 404, head=head)

    def _handle(self, head=False):
        path = urlparse(self.path).path
        if path.startswith('/api/'):
            return self._api(path, head=head)
        rel = path.lstrip('/')
        if rel == '':
            rel = 'index.html'
        # Never expose the /pro folder even if an old build left one behind.
        if rel in ('pro', 'pro/') or rel.startswith('pro/thanks'):
            rel = 'index.html'
        target = (DIST / rel).resolve()
        try:
            target.relative_to(DIST.resolve())
        except ValueError:
            return self._send(404, 'not found', 'text/plain', head=head)
        if target.is_dir():
            target = target / 'index.html'
        if not target.is_file():
            # SPA fallback for unknown non-file routes.
            if '.' not in Path(rel).name:
                target = DIST / 'index.html'
            else:
                return self._send(404, 'not found', 'text/plain', head=head)
        ctype = MIME.get(target.suffix.lower(), 'application/octet-stream')
        return self._send(200, target.read_bytes(), ctype, head=head)

    def do_GET(self):
        self._handle()

    def do_HEAD(self):
        self._handle(head=True)

    def do_POST(self):
        length = int(self.headers.get('Content-Length') or 0)
        if length and not urlparse(self.path).path.startswith('/api/voice/try'):
            self.rfile.read(length)
        if urlparse(self.path).path.startswith('/api/'):
            return self._api(urlparse(self.path).path)
        return self._send(405, 'method not allowed', 'text/plain')


if __name__ == '__main__':
    srv = ThreadingHTTPServer(('127.0.0.1', PORT), Handler)
    print(f'listening on http://127.0.0.1:{PORT} PRO_ON={PRO_ON} STRIPE_ON={STRIPE_ON} VOICE_PROXY={VOICE_PROXY}', flush=True)
    srv.serve_forever()
