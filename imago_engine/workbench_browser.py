"""Local authenticated, read-only browser Workbench. No provider registration."""
import argparse
import hmac
import json
import secrets
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from .workbench_inspect import inspect_world, VIEWS

HTML = b"""<!doctype html>
<html lang="en"><meta charset="utf-8"><title>Imago Workbench</title>
<h1>Imago Workbench</h1><p>Read-only inspection of the operator-selected world.</p>
<label>Session token <input id="token" type="password" autocomplete="off"></label>
<label>View <select id="view"><option>summary</option><option>entities</option><option>frames</option><option>placements</option><option>portals</option><option>clock</option><option>ledger</option><option>assets</option></select></label>
<label>Offset <input id="offset" type="number" min="0" value="0"></label>
<label>Expected world revision <input id="revision" type="number" min="0"></label>
<label>After revision <input id="after" type="number" min="0" value="0"></label>
<label>Limit <input id="limit" type="number" min="1" max="100" value="50"></label>
<button id="inspect">Inspect</button><pre id="result" aria-live="polite"></pre>
<script src="/workbench.js" defer></script></html>
"""
JS = b"""'use strict';
document.getElementById('inspect').addEventListener('click', async () => {
    const result = document.getElementById('result');
    const token = document.getElementById('token').value;
    const query = new URLSearchParams({view: document.getElementById('view').value,
                                      offset: document.getElementById('offset').value,
                                      after: document.getElementById('after').value,
                                      limit: document.getElementById('limit').value});
    const revision = document.getElementById('revision').value;
    if (revision !== '') query.set('revision', revision);
    try {
        const response = await fetch('/api/inspect?' + query, {
            headers: {Authorization: 'Bearer ' + token}, cache: 'no-store',
            credentials: 'omit', redirect: 'error'
        });
        if (!response.ok) { result.textContent = 'Inspection rejected (' + response.status + ')'; return; }
        result.textContent = JSON.stringify(await response.json(), null, 2);
    } catch (_) { result.textContent = 'Inspection unavailable'; }
});
"""


class WorkbenchServer(HTTPServer):
    # Single synchronous request at a time; no unbounded worker pool.
    def __init__(self, world, port=0, *, library=None):
        self.world = Path(world).resolve(strict=True)
        if not self.world.is_file():
            raise ValueError("expected existing database")
        self.library = Path(library).resolve(strict=True) if library is not None else None
        if self.library is not None and not self.library.is_file():
            raise ValueError("expected existing library")
        self.token = secrets.token_urlsafe(32)
        super().__init__(("127.0.0.1", port), Handler)
        self.authority = "127.0.0.1:" + str(self.server_port)

    def get_request(self):
        sock, address = super().get_request()
        sock.settimeout(5)
        return sock, address


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        # Never log URLs, credentials or caller-supplied header values.
        pass

    def send_payload(self, status, payload, kind="text/plain; charset=utf-8"):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy",
                         "default-src 'none'; script-src 'self'; connect-src 'self'; "
                         "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        # Reject DNS rebinding, cross-origin fetch and ambiguous headers.
        if self.headers.get_all("Host") != [self.server.authority]:
            return self.send_payload(403, b"Rejected")
        origins = self.headers.get_all("Origin")
        if origins is not None and origins != ["http://" + self.server.authority]:
            return self.send_payload(403, b"Rejected")
        if self.headers.get("Sec-Fetch-Site") not in (None, "none", "same-origin"):
            return self.send_payload(403, b"Rejected")
        if len(self.path) > 1024 or not self.path.startswith("/") or self.path.startswith("//"):
            return self.send_payload(400, b"Rejected")
        try:
            url = urlsplit(self.path)
        except ValueError:
            return self.send_payload(400, b"Rejected")
        if url.fragment or url.netloc or url.scheme:
            return self.send_payload(400, b"Rejected")
        if url.path == "/" and not url.query:
            return self.send_payload(200, HTML, "text/html; charset=utf-8")
        if url.path == "/workbench.js" and not url.query:
            return self.send_payload(200, JS, "text/javascript; charset=utf-8")
        if url.path != "/api/inspect":
            return self.send_payload(404, b"Not found")
        auth = self.headers.get_all("Authorization")
        expected = "Bearer " + self.server.token
        if (auth is None or len(auth) != 1 or
                not hmac.compare_digest(auth[0].encode("utf-8"), expected.encode("ascii"))):
            return self.send_payload(401, b"Authentication required")
        try:
            query = parse_qs(url.query, keep_blank_values=True, strict_parsing=True, max_num_fields=5)
            if set(query) - {"after", "limit", "view", "offset", "revision"}:
                raise ValueError("unsupported parameter")
            args = {}
            for name, values in query.items():
                if len(values) != 1:
                    raise ValueError("ambiguous argument")
                if name == "view":
                    if values[0] not in VIEWS:
                        raise ValueError("unsupported view")
                    args[name] = values[0]
                    continue
                if not values[0].isascii() or not values[0].isdecimal() or len(values[0]) > 18:
                    raise ValueError("invalid bounds")
                args[name] = int(values[0])
            if args.get("limit", 50) not in range(1, 101):
                raise ValueError("invalid limit")
        except ValueError:
            return self.send_payload(400, b"Rejected")
        try:
            result = inspect_world(self.server.world, library=self.server.library, **args)
            payload = json.dumps(result, sort_keys=True, allow_nan=False).encode("utf-8")
        except Exception:
            return self.send_payload(503, b"Inspection unavailable")
        return self.send_payload(200, payload, "application/json")

    def do_POST(self):
        return self.send_payload(405, b"Read only")

    do_PUT = do_PATCH = do_DELETE = do_POST


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--world", required=True)
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--library")
    args = parser.parse_args()
    with WorkbenchServer(args.world, args.port, library=args.library) as server:
        print("Local Workbench: http://" + server.authority + "/", file=sys.stderr)
        print("Session token (paste into browser; do not share): " + server.token, file=sys.stderr, flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
