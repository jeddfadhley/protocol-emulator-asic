"""Read-only GitHub API helper for the home-signoff workflows (stdlib only).

  python3 fetch.py run RUN_ID                      -> one line: gds run ID: branch sha created conclusion
  python3 fetch.py artifact-info RUN_ID NAME       -> one line: NAME: size bytes, expires ..., expired=...
  python3 fetch.py artifact RUN_ID NAME DIR        -> download + unzip the artifact into DIR
  python3 fetch.py latest WORKFLOW BRANCH          -> ID of the latest successful run (empty if none)

Repository: $SRC_REPO (default jeddfadhley/protocol-emulator-asic). Token: $GH_TOKEN.
"""
import io
import json
import os
import sys
import urllib.parse
import urllib.request
import zipfile

REPO = os.environ.get("SRC_REPO", "jeddfadhley/protocol-emulator-asic")
API = "https://api.github.com"


def req(url, raw=False):
    r = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json",
                                             "User-Agent": "home-signoff"})
    tok = os.environ.get("GH_TOKEN")
    if tok:
        # not forwarded on the redirect to the blob store
        r.add_unredirected_header("Authorization", f"Bearer {tok}")
    with urllib.request.urlopen(r, timeout=600) as f:
        data = f.read()
    return data if raw else json.loads(data)


def artifact(run, name):
    arts = req(f"{API}/repos/{REPO}/actions/runs/{run}/artifacts?per_page=100")["artifacts"]
    a = [x for x in arts if x["name"] == name]
    if not a:
        sys.exit(f"no artifact {name} in run {run}")
    return a[0]


def main():
    cmd = sys.argv[1]
    if cmd == "run":
        r = req(f"{API}/repos/{REPO}/actions/runs/{sys.argv[2]}")
        print(f"gds run {r['id']}: {r['head_branch']} {r['head_sha'][:9]} {r['created_at']} {r['conclusion']}")
    elif cmd == "artifact-info":
        a = artifact(sys.argv[2], sys.argv[3])
        print(f"{a['name']}: {a['size_in_bytes']} bytes, expires {a['expires_at']}, "
              f"expired={str(a['expired']).lower()}")
    elif cmd == "artifact":
        a = artifact(sys.argv[2], sys.argv[3])
        z = zipfile.ZipFile(io.BytesIO(req(a["archive_download_url"], raw=True)))
        z.extractall(sys.argv[4])
        print(f"{sys.argv[3]} from run {sys.argv[2]}: {len(z.namelist())} files")
    elif cmd == "latest":
        q = urllib.parse.urlencode({"branch": sys.argv[3], "status": "success", "per_page": 1})
        r = req(f"{API}/repos/{REPO}/actions/workflows/{sys.argv[2]}/runs?{q}")["workflow_runs"]
        print(r[0]["id"] if r else "")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
