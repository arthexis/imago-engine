import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path

from imago_engine.world import World
from imago_engine.workbench_browser import WorkbenchServer
from imago_engine.workbench_inspect import inspect_world


class WorkbenchBrowserTests(unittest.TestCase):
    def test_authenticated_loopback_parity_and_fences(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "fixture.db"
            with self.assertRaises(FileNotFoundError):
                WorkbenchServer(path)
            self.assertFalse(path.exists())
            w = World(path)
            try:
                with WorkbenchServer(path) as server:
                    self.assertEqual(server.server_address[0], "127.0.0.1")
                    thread = threading.Thread(target=server.serve_forever)
                    thread.start()
                    def call(path, headers=None, method="GET"):
                        conn = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
                        try:
                            conn.request(method, path, headers=headers or {})
                            r = conn.getresponse()
                            return r.status, r.read(), dict(r.getheaders())
                        finally:
                            conn.close()
                    try:
                        token = {"Authorization": "Bearer " + server.token}
                        status, html, headers = call("/")
                        self.assertEqual(status, 200)
                        self.assertNotIn(server.token.encode(), html)
                        self.assertEqual(headers["Cache-Control"], "no-store")
                        self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])
                        self.assertEqual(call("/api/inspect")[0], 401)
                        self.assertEqual(call("/api/inspect", {"Authorization": "Bearer wrong"})[0], 401)
                        status, body, headers = call("/api/inspect?after=0&limit=1", token)
                        self.assertEqual(status, 200)
                        self.assertEqual(json.loads(body), inspect_world(path, limit=1))
                        self.assertNotIn("Access-Control-Allow-Origin", headers)
                        self.assertEqual(call("/api/inspect?revision=1", token)[0], 409)
                        self.assertEqual(call("/api/inspect?revision=9223372036854775807", token)[0], 409)
                        self.assertEqual(call("/api/inspect?revision=9223372036854775808", token)[0], 400)
                        self.assertEqual(call("/api/inspect?view=clock&offset=1", token)[0], 400)
                        self.assertEqual(call("/api/inspect?view=entities&after=1", token)[0], 400)
                        self.assertEqual(call("/api/inspect?revision=0", token)[0], 200)
                        self.assertIn(b'id="next"', html)
                        self.assertIn(b'id="restart"', html)
                        for query in ("path=/etc/passwd", "limit=101", "after=-1", "limit=1&limit=2", "limit=1&extra=2", "limit="):
                            self.assertEqual(call("/api/inspect?" + query, token)[0], 400, query)
                        self.assertEqual(call("/api/inspect", dict(token, Host="evil.example"))[0], 403)
                        self.assertEqual(call("/api/inspect", dict(token, Origin="https://evil.example"))[0], 403)
                        self.assertEqual(call("/api/inspect", dict(token, **{"Sec-Fetch-Site": "cross-site"}))[0], 403)
                        self.assertEqual(call("/api/inspect", token, method="POST")[0], 405)
                        self.assertEqual(call("/etc/passwd", token)[0], 404)
                        self.assertEqual(w.revision, 0)
                    finally:
                        server.shutdown()
                        thread.join(timeout=5)
                        self.assertFalse(thread.is_alive())
            finally:
                w.close()
