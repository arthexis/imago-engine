import io
import json
import tempfile
import unittest
from pathlib import Path
from imago_engine.world import World
from imago_engine.workbench_inspect import inspect_world
from imago_engine.workbench_mcp import serve


class WorkbenchMCPTests(unittest.TestCase):
    def test_stdio_parity_and_path_fencing(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "fixture.db"
            w = World(path)
            try:
                requests = [
                    {"method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
                    {"method": "tools/list"},
                    {"method": "tools/call", "params": {"name": "workbench_inspect", "arguments": {"limit": 1}}},
                    {"method": "tools/call", "params": {"name": "workbench_inspect", "arguments": {"path": "/etc/passwd"}}},
                    {"method": "tools/call", "params": {"name": "workbench_inspect", "arguments": {"limit": True}}},
                ]
                source = io.BytesIO(b"".join((json.dumps(dict(r, jsonrpc="2.0", id=i))+"\n").encode()
                                             for i, r in enumerate(requests)))
                sink = io.BytesIO()
                serve(path, source, sink)
                rows = [json.loads(line)["result"] for line in sink.getvalue().splitlines()]
                self.assertEqual(rows[1]["tools"][0]["name"], "workbench_inspect")
                self.assertEqual(json.loads(rows[2]["content"][0]["text"]), inspect_world(path, limit=1))
                self.assertTrue(rows[3]["isError"])
                self.assertTrue(rows[4]["isError"])
                self.assertEqual(w.revision, 0)
            finally:
                w.close()
