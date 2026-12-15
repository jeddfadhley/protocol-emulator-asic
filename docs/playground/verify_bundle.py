"""Write the playground's "Verify with the real model" bundle: verify/model.zip, the repo's own Python
model (the sw/pemu modules verify_run.py imports, unmodified) and verify_run.py, for verify-worker.js to
run in Pyodide. docs/site/build_site.py calls bundle() when it publishes the playground.

    python3 docs/playground/verify_bundle.py OUT_DIR     (writes OUT_DIR/verify/)
"""
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
FIXED = (2026, 1, 1, 0, 0, 0)    # zip timestamps, so the archive depends only on the files

# Lists the sw/pemu files verify_run.py loads, after a timing verdict (so its lazy imports count too; a replay needs only pemu.model).
LIST = r"""
import json, sys
sys.path[:0] = [sys.argv[1], sys.argv[2]]
import verify_run
verify_run.verdict(open(sys.argv[3]).read(), {"autopull": False, "autopush": False, "pull_thresh": 16, "push_thresh": 16, "crc_in": False, "crc_out": False})
files = sorted({m.__file__ for m in list(sys.modules.values()) if getattr(m, "__file__", None) and m.__name__.split(".")[0] == "pemu"})
print(json.dumps(files))
"""


def files():
    sw = os.path.join(ROOT, "sw")
    out = subprocess.run([sys.executable, "-c", LIST, sw, HERE, os.path.join(sw, "programs", "uart_tx.pasm")],
        capture_output=True, text=True, check=True, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}).stdout
    rel = [os.path.relpath(f, sw).replace(os.sep, "/") for f in json.loads(out)]
    return sorted(rel)


def bundle(out):
    """Write out/verify/model.zip and verify-worker.js; return {name: short hash} for cache-busting URLs."""
    dest = os.path.join(out, "verify")
    os.makedirs(dest, exist_ok=True)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for rel in files():
            info = zipfile.ZipInfo(rel, FIXED)
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, open(os.path.join(ROOT, "sw", rel), "rb").read())
        info = zipfile.ZipInfo("verify_run.py", FIXED)
        info.compress_type = zipfile.ZIP_DEFLATED
        z.writestr(info, open(os.path.join(HERE, "verify_run.py"), "rb").read())
    data = buf.getvalue()
    open(os.path.join(dest, "model.zip"), "wb").write(data)
    shutil.copyfile(os.path.join(HERE, "verify-worker.js"), os.path.join(dest, "verify-worker.js"))
    h = lambda b: hashlib.sha256(b).hexdigest()[:10]
    return {"zip": h(data), "worker": h(open(os.path.join(HERE, "verify-worker.js"), "rb").read()), "bytes": len(data),
            "rev": revision()}


def revision():
    """The commit the bundled files come from, or "" if the checkout's copies differ from it (no link then)."""
    git = lambda *a: subprocess.run(["git", "-C", ROOT, *a], capture_output=True, text=True).stdout.strip()
    rev = git("rev-parse", "--short=8", "HEAD") or os.environ.get("GITHUB_SHA", "")[:8]
    return "" if git("status", "--porcelain", "--", "sw/pemu", "docs/playground/verify_run.py") else rev


if __name__ == "__main__":
    print(bundle(sys.argv[1]))
