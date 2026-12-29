"""Local stdio MCP adapter for the same bounded read-only Workbench function.

The operator selects the database at startup. Requests cannot select files,
execute SQL or modify the world. No provider registration or network listener.
"""
import argparse
import json
import sys
from pathlib import Path
from .workbench_inspect import inspect_world, VIEWS

MAX_LINE = 16384
VERSIONS = ("2024-11-05", "2025-03-26", "2025-06-18")
TOOL = {
    "name": "workbench_inspect",
    "description": "Read a bounded snapshot of the operator-selected world.",
    "inputSchema": {"type": "object", "additionalProperties": False,
                    "properties": {"after": {"type": "integer", "minimum": 0},
                                   "limit": {"type": "integer", "minimum": 1, "maximum": 100},
                                   "view": {"type": "string", "enum": list(VIEWS)},
                                   "offset": {"type": "integer", "minimum": 0, "maximum": 100000},
                                   "revision": {"type": "integer", "minimum": 0}}},
    "annotations": {"readOnlyHint": True, "destructiveHint": False,
                    "idempotentHint": True, "openWorldHint": False},
}


def call_inspect(path, arguments, *, library=None):
    if not isinstance(arguments, dict) or set(arguments) - {"after", "limit", "view", "offset", "revision"}:
        raise ValueError("invalid inspection arguments")
    return inspect_world(path, library=library, **arguments)


def serve(path, source, sink, *, library=None):
    path = Path(path).resolve(strict=True)
    library = Path(library).resolve(strict=True) if library is not None else None
    initialized = False
    def send(message):
        sink.write((json.dumps(message, ensure_ascii=True, allow_nan=False) + "\n").encode())
        sink.flush()
    while True:
        raw = source.readline(MAX_LINE + 1)
        if not raw:
            return
        if len(raw) > MAX_LINE or not raw.endswith(b"\n"):
            return  # close rather than process a partial request
        ident = None
        try:
            msg = json.loads(raw)
            if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0":
                raise ValueError("invalid RPC")
            ident = msg.get("id")
            if "id" not in msg:
                continue  # notifications never invoke tools
            if type(ident) not in (int, str):
                raise ValueError("invalid RPC id")
            method = msg.get("method")
            params = msg.get("params", {})
            if not isinstance(params, dict):
                raise ValueError("invalid parameters")
            if method == "initialize":
                version = params.get("protocolVersion")
                if version not in VERSIONS:
                    version = VERSIONS[-1]
                initialized = True
                result = {"protocolVersion": version, "capabilities": {"tools": {}},
                          "serverInfo": {"name": "imago-workbench", "version": "0.1.0"}}
            elif method == "ping":
                result = {}
            elif not initialized:
                raise ValueError("initialize first")
            elif method == "tools/list":
                result = {"tools": [TOOL]}
            elif method == "tools/call" and params.get("name") == TOOL["name"]:
                try:
                    data = call_inspect(path, params.get("arguments", {}), library=library)
                    result = {"content": [{"type": "text", "text": json.dumps(data, sort_keys=True)}]}
                except Exception:
                    # Do not expose database paths or SQLite exception details.
                    result = {"content": [{"type": "text", "text": "Inspection rejected"}],
                              "isError": True}
            else:
                send({"jsonrpc": "2.0", "id": ident,
                      "error": {"code": -32601, "message": "Method not found"}})
                continue
            send({"jsonrpc": "2.0", "id": ident, "result": result})
        except (ValueError, TypeError):
            send({"jsonrpc": "2.0", "id": ident,
                  "error": {"code": -32600, "message": "Invalid request"}})


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--world", required=True)
    p.add_argument("--library")
    a = p.parse_args()
    serve(a.world, sys.stdin.buffer, sys.stdout.buffer, library=a.library)


if __name__ == "__main__":
    main()
