"""The kiosk screen's local web server.

- Serves the built kiosk UI (kiosk-app/dist) with a fallback to index.html for its routes, and the
  pickup station screen (pickup.html) at /pickup for the locker wall's own screen.
- Forwards /api/<path> to the base as /v1/<path> (a path that already starts /api/v1 isn't doubled), so the
  screen sees one origin. The machine key is not added: the screen orders like any customer, with its own
  X-Order-Token and Idempotency-Key. X-Forwarded-For carries the screen's caller, so the base's rate limits
  count each phone or customer, not the edge.
- GET /edge/status says whether the edge is online, the dairy lock and the module states, so the
  screen can show "temporarily closed" when the edge can't reach the backend.
"""
import json
import logging
import mimetypes
import os
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

logger = logging.getLogger('edge.server')

FORWARD_REQUEST = ('Content-Type', 'Accept', 'Accept-Language', 'Authorization', 'Cookie', 'X-CSRFToken',
                   'X-Order-Token', 'Idempotency-Key')
FORWARD_REPLY = ('Content-Type', 'Set-Cookie', 'Cache-Control', 'Location', 'Retry-After')


def api_path(path):
    """/api/shops?x=1 -> /v1/shops?x=1; /api/v1/shops is left as /v1/shops."""
    rest = path[len('/api'):] or '/'
    return rest if rest == '/v1' or rest.startswith(('/v1/', '/v1?')) else '/v1' + rest


def make_handler(backend_url, ui_dir, status=None, timeout=15.0):
    backend_url = backend_url.rstrip('/')
    ui_dir = os.path.realpath(ui_dir) if ui_dir else None

    class Handler(BaseHTTPRequestHandler):
        server_version = 'KioskEdge'

        def log_message(self, fmt, *args):
            logger.debug("%s %s", self.address_string(), fmt % args)

        def reply(self, code, body, content_type='application/json', headers=()):
            self.send_response(code)
            self.send_header('Content-Type', content_type)
            self.send_header('Content-Length', str(len(body)))
            for name, value in headers:
                self.send_header(name, value)
            self.end_headers()
            if self.command != 'HEAD':
                self.wfile.write(body)

        def proxy(self):
            length = int(self.headers.get('Content-Length') or 0)
            body = self.rfile.read(length) if length else None
            headers = {h: self.headers[h] for h in FORWARD_REQUEST if self.headers.get(h)}
            headers['X-Forwarded-For'] = ', '.join(filter(None, [self.headers.get('X-Forwarded-For'), self.client_address[0]]))
            url = backend_url + api_path(self.path)
            req = urllib.request.Request(url, data=body, method=self.command, headers=headers)
            try:
                try:
                    res = urllib.request.urlopen(req, timeout=timeout)
                except urllib.error.HTTPError as e:
                    res = e
                with res:
                    data = res.read()
                    passed = [(h, v) for h in FORWARD_REPLY if h != 'Content-Type' for v in res.headers.get_all(h) or []]
                    self.reply(res.status, data, res.headers.get('Content-Type', 'application/octet-stream'), passed)
            except OSError as e:
                logger.warning("Backend unreachable for %s %s: %s", self.command, self.path, e)
                self.reply(502, json.dumps({'error': "The shop is offline right now. Please try again later.",
                                            'reason': 'edge_offline'}).encode())

        def static(self):
            if not ui_dir:
                return self.reply(404, b'{"error": "No kiosk UI here: build kiosk-app first."}')
            rel = self.path.split('?', 1)[0].split('#', 1)[0].lstrip('/')
            path = os.path.realpath(os.path.join(ui_dir, rel))
            if not path.startswith(ui_dir + os.sep) or not os.path.isfile(path):
                # a screen route, e.g. /collect; the pickup station's screen is its own page
                page = 'pickup.html' if rel == 'pickup' or rel.startswith('pickup/') else 'index.html'
                path = os.path.join(ui_dir, page)
            if not os.path.isfile(path):
                return self.reply(404, b'{"error": "No index.html: build kiosk-app first."}')
            with open(path, 'rb') as f:
                data = f.read()
            kind = mimetypes.guess_type(path)[0] or 'application/octet-stream'
            # hashed asset names change with each build; index.html must always be fresh
            cache = 'no-cache' if path.endswith('.html') else 'public, max-age=31536000, immutable'
            self.reply(200, data, kind, [('Cache-Control', cache)])

        def route(self):
            if self.path == '/api' or self.path.startswith('/api/'):
                return self.proxy()
            if self.path.split('?')[0] == '/edge/status' and self.command in ('GET', 'HEAD'):
                return self.reply(200, json.dumps(status() if status else {}).encode())
            if self.command in ('GET', 'HEAD'):
                return self.static()
            self.reply(405, b'{"error": "Method not allowed."}')

        do_GET = do_HEAD = do_POST = do_PUT = do_PATCH = do_DELETE = do_OPTIONS = route

    return Handler


def serve(host, port, backend_url, ui_dir, status=None):
    """Starts the server; call serve_forever() on the result (in a thread)."""
    return ThreadingHTTPServer((host, port), make_handler(backend_url, ui_dir, status))
