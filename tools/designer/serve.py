"""Serve the Chronium video designer on this computer only.

    python3 tools/designer/serve.py               then open http://localhost:8742/
    python3 tools/designer/serve.py --chip ../pemu-video2   use another checkout's chip programs

The page is plain files (plain `python3 -m http.server` from the repo root
also shows it). This server adds one thing: POST /api/build turns a design
into the host's register writes with the build command's own code
(sw/pemu/video.py, `Design(...).writes()` and `.budget()`), so the page can
run those writes on the exact chip model (docs/playground/pemu.js) in the
browser. Until sw/pemu/video.py draws scenes, /api/build answers
{"ok": false, "waiting": "..."} and the page says so.

    python3 tools/designer/serve.py --writes DESIGN.json   prints the same JSON
    (exit 0 built, 3 waiting for the chip programs, 2 design error); used by
    tools/designer/test_designer.js.
"""

import argparse
import http.server
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def build(design, chip):
    """{"ok": True, "writes", "budget"} or {"ok": False, "waiting" | "error"}."""
    sw = os.path.join(os.path.abspath(chip), "sw")
    if sw not in sys.path:
        sys.path.insert(0, sw)
    try:
        from pemu import video
    except ImportError:
        return {"ok": False, "waiting": f"no sw/pemu/video.py in {chip}: the chip programs (branch video2) are not here yet"}
    try:
        d = video.Design(design, os.path.join(sw, "designs"))
    except Exception as e:  # DesignError and anything the loader raises
        msg = str(e)
        if "scene" in msg and ("unknown" in msg.lower() or "not" in msg.lower()):
            return {"ok": False, "waiting": f"the build command does not draw scenes yet: {msg}"}
        return {"ok": False, "error": msg}
    if not getattr(d, "scene", None):
        return {"ok": False, "waiting": "this sw/pemu/video.py loads the file but does not draw the scene yet (video2 in progress)"}
    try:
        return {"ok": True, "writes": d.writes(), "budget": d.budget(), "chip": os.path.abspath(chip)}
    except Exception as e:
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}


class Handler(http.server.SimpleHTTPRequestHandler):
    chip = ROOT

    def __init__(self, *a, **k):
        super().__init__(*a, directory=ROOT, **k)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            self.send_response(302)
            self.send_header("Location", "/tools/designer/")
            self.end_headers()
            return
        super().do_GET()

    def do_POST(self):
        if self.path != "/api/build":
            self.send_error(404)
            return
        try:
            n = int(self.headers.get("Content-Length", 0))
            body = build(json.loads(self.rfile.read(n)), self.chip)
        except Exception as e:
            body = {"ok": False, "error": f"{type(e).__name__}: {e}"}
        data = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, fmt, *args):
        if args and "/api/" in str(args[0]):
            super().log_message(fmt, *args)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--port", type=int, default=8742)
    ap.add_argument("--chip", default=ROOT, help="checkout whose sw/pemu/video.py builds the programs (default: this one)")
    ap.add_argument("--writes", metavar="DESIGN", help="print the build JSON for a design file and exit")
    a = ap.parse_args()
    if a.writes:
        with open(a.writes) as f:
            r = build(json.load(f), a.chip)
        print(json.dumps(r))
        return 0 if r["ok"] else (3 if "waiting" in r else 2)
    Handler.chip = a.chip
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    print(f"Chronium video designer: open http://localhost:{a.port}/   (chip programs from {os.path.abspath(a.chip)}; Ctrl+C stops)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
