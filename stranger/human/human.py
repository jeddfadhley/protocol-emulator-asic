"""Human stranger round: the organiser's tools (stranger/human/README.md).

    python3 stranger/human/human.py round <UTC time>          # drand round at a whole minute
    python3 stranger/human/human.py beacon draw|seed <round> [OUTDIR]
    python3 stranger/human/human.py back <decoder> <zip|folder> [--rehearsal]
    python3 stranger/human/human.py make reviewer <decoder> <dir> [--rehearsal]
    python3 stranger/human/human.py back reviewer <decoder> <dir> [--rehearsal]

round   prints the drand quicknet round published at a UTC time such as
        2027-01-09T11:30Z: (t - 1692803367) / 3 + 1.
beacon  waits for the round, fetches it from four relays, needs two that
        agree, and writes stranger/beacon-human-draw.txt (draw) or
        stranger/beacon-human.txt (seed; judge.py reads it) and the relays'
        answers to OUTDIR (default stranger/results-human/).
back    copies the volunteer's hand-in (the zip they sent, or the unzipped
        stranger/<decoder>/ folder) to stranger/<decoder>-human/, writes
        the Round 5 shim attempt.py (r5common.shim, as round5.py build) and
        HANDIN.txt with the zip's SHA-256 and the file list. With
        --rehearsal the folder is stranger/<decoder>-human-rehearsal/
        (seeded "rehearsal"; never committed).
make reviewer   the host-help reviewer's sandbox for this one hand-in:
        the hand-in (without the shim) and its task sheet; prompt
        stranger/human/prompt-reviewer.txt. Run it with
        stranger/human/run_session.sh, then `back reviewer`.
"""
import datetime
import hashlib
import json
import os
import shutil
import sys
import time
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
STR = os.path.dirname(HERE)
ROOT = os.path.dirname(STR)
sys.path.insert(0, os.path.join(ROOT, "sw"))
sys.path.insert(0, STR)
sys.path.insert(0, os.path.join(STR, "round5"))
import round3 as R                            # noqa: E402  (sitecustomize access log)
import r5common                               # noqa: E402

GENESIS = 1692803367
CHAIN = "52db9ba70e0cc0f6eaf7803dd07447a1f5477735fd3f661792ba94600c84e971"
RELAYS = ["https://api.drand.sh", "https://drand.cloudflare.com", "https://api2.drand.sh",
          "https://api3.drand.sh"]
SUFFIX = "-human"
IGNORE = R.IGNORE


def shortlist():
    path = os.path.join(STR, "human-shortlist.txt")
    return [ln.split("#")[0].strip() for ln in open(path) if ln.split("#")[0].strip()]


def check_decoder(decoder, rehearsal):
    if not os.path.isfile(os.path.join(STR, "r5", decoder, "hidden.py")):
        sys.exit(f"no Round 5 hidden test for {decoder}")
    if not rehearsal and decoder not in shortlist():
        sys.exit(f"{decoder} is not in human-shortlist.txt (use --rehearsal for a dry run)")


def folder(decoder, rehearsal):
    return os.path.join(STR, decoder + SUFFIX + ("-rehearsal" if rehearsal else ""))


def drand_round(when):
    t = datetime.datetime.fromisoformat(when.replace("Z", "+00:00"))
    if t.tzinfo is None:
        sys.exit("give the time in UTC, ending in Z")
    s = int(t.timestamp())
    if s % 60:
        sys.exit("use a whole minute")
    return (s - GENESIS) // 3 + 1


def _get(relay, rnd):
    req = urllib.request.Request(f"{relay}/{CHAIN}/public/{rnd}", headers={"User-Agent": "curl/8.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode()


def beacon(kind, rnd, outdir):
    out = os.path.join(STR, "beacon-human-draw.txt" if kind == "draw" else "beacon-human.txt")
    if os.path.exists(out):
        print(os.path.basename(out), "exists:", open(out).read().strip())
        return 0
    publish = GENESIS + (rnd - 1) * 3
    while time.time() < publish + 5:
        print(time.strftime("%H:%M:%S"), f"round {rnd} not yet published", flush=True)
        time.sleep(min(60, max(5, publish + 5 - time.time())))
    texts, used = [], []
    for relay in RELAYS:
        try:
            texts.append(_get(relay, rnd))
            used.append(relay)
        except Exception as e:                # noqa: BLE001
            print(f"{relay}: {e} (not used)")
    keys = [(b["round"], b["randomness"], b["signature"]) for b in map(json.loads, texts)]
    if len(keys) < 2 or len(set(keys)) != 1 or keys[0][0] != rnd:
        print("need two relays that agree:", used, keys)
        return 1
    with open(out, "w") as f:
        f.write(keys[0][1] + "\n")
    os.makedirs(outdir, exist_ok=True)
    for relay, t in zip(used, texts):
        name = relay.split("//")[1].replace(".", "_")
        with open(os.path.join(outdir, f"beacon-human-{kind}-{name}.json"), "w") as f:
            f.write(t)
    print(f"drand round {rnd}: {keys[0][1]} (same on {', '.join(used)}) -> {os.path.basename(out)}")
    return 0


def back(decoder, src, rehearsal):
    check_decoder(decoder, rehearsal)
    out = folder(decoder, rehearsal)
    if os.path.exists(out):
        sys.exit(f"{out} exists; not overwriting")
    tmp, digest = None, None
    if os.path.isfile(src) and src.endswith(".zip"):
        digest = hashlib.sha256(open(src, "rb").read()).hexdigest()
        tmp = out + ".unzip"
        with zipfile.ZipFile(src) as z:
            for n in z.namelist():           # no absolute paths or '..' in a zip we unpack
                if n.startswith("/") or ".." in n.split("/"):
                    sys.exit(f"refusing zip entry {n!r}")
            z.extractall(tmp)
        hits = [d for d, _, fs in os.walk(tmp) if "handin.py" in fs and "__MACOSX" not in d]
        if len(hits) != 1:
            shutil.rmtree(tmp)
            sys.exit(f"the zip must hold exactly one handin.py; found {len(hits)}")
        src = hits[0]
    if not os.path.isfile(os.path.join(src, "handin.py")):
        sys.exit(f"{src} has no handin.py")
    shutil.copytree(src, out, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store",
                                                           "__MACOSX", "attempt.py"))
    if tmp:
        shutil.rmtree(tmp)
    files = sorted(os.path.relpath(os.path.join(d, f), out) for d, _, fs in os.walk(out) for f in fs)
    with open(os.path.join(out, "attempt.py"), "w") as f:
        f.write(r5common.shim(decoder).replace("Round 5 hand-in", "Human stranger hand-in")
                .replace("by stranger/round5.py build", "by stranger/human/human.py back"))
    with open(os.path.join(out, "HANDIN.txt"), "w") as f:
        f.write(f"hand-in for {decoder}{' (REHEARSAL)' if rehearsal else ''}\n")
        f.write(f"zip sha256: {digest or '(given as a folder, no zip)'}\n")
        f.write("files (sha256):\n")
        for rel in files:
            h = hashlib.sha256(open(os.path.join(out, rel), "rb").read()).hexdigest()
            f.write(f"  {h}  {rel}\n")
    print(f"copied -> {os.path.relpath(out, ROOT)} ({len(files)} files); wrote attempt.py, HANDIN.txt")


def make_reviewer(decoder, dest, rehearsal):
    check_decoder(decoder, rehearsal)
    hand = folder(decoder, rehearsal)
    name = os.path.basename(hand)
    if not os.path.isdir(hand):
        sys.exit(f"no hand-in folder {hand} (run back first)")
    dest = os.path.abspath(dest)
    if os.path.exists(dest):
        sys.exit(f"{dest} exists; give a new directory")
    if dest.startswith(ROOT + os.sep):
        sys.exit("the sandbox must be outside the repository")
    src = {}
    for d, _, fs in os.walk(hand):
        for f in fs:
            if f in ("attempt.py", "HANDIN.txt") or f.endswith(".pyc") or "__pycache__" in d:
                continue
            full = os.path.join(d, f)
            src[f"stranger/{name}/" + os.path.relpath(full, hand)] = full
    src[f"stranger/r5/{decoder}/TASK.md"] = os.path.join(STR, "r5", decoder, "TASK.md")
    for rel, path in src.items():
        out = os.path.join(dest, rel)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        shutil.copy2(path, out)
        os.chmod(out, 0o444)
    for d in (".tmp", ".access", ".harness", "stranger/results-human"):
        os.makedirs(os.path.join(dest, d))
    with open(os.path.join(dest, ".harness", "sitecustomize.py"), "w") as f:
        f.write(R.SITECUSTOMIZE)
    prompt = open(os.path.join(HERE, "prompt-reviewer.txt")).read()
    with open(os.path.join(dest, "PROMPT.txt"), "w") as f:
        f.write(prompt.replace("{decoder}", decoder).replace("{folder}", name))
    head = os.popen(f"git -C '{ROOT}' rev-parse HEAD").read().strip()
    with open(os.path.join(dest, "SOURCE.txt"), "w") as f:
        f.write(f"human stranger reviewer{' (REHEARSAL)' if rehearsal else ''}\ncommit {head}\n")
    print(f"reviewer sandbox for {name}: {dest}, {len(src)} files")


def back_reviewer(decoder, dest, rehearsal):
    src = os.path.join(dest, "stranger", "results-human", "review.md")
    out_dir = os.path.join(STR, "results-human" + ("-rehearsal" if rehearsal else ""))
    os.makedirs(out_dir, exist_ok=True)
    shutil.copy2(src, os.path.join(out_dir, "review.md"))
    print(f"copied review.md -> {os.path.relpath(out_dir, ROOT)}/")


if __name__ == "__main__":
    a = [x for x in sys.argv[1:] if x != "--rehearsal"]
    reh = "--rehearsal" in sys.argv
    try:
        if a[0] == "round":
            print(drand_round(a[1]))
        elif a[0] == "beacon" and a[1] in ("draw", "seed"):
            sys.exit(beacon(a[1], int(a[2]), a[3] if len(a) > 3 else os.path.join(STR, "results-human")))
        elif a[0] == "back" and a[1] == "reviewer":
            back_reviewer(a[2], a[3], reh)
        elif a[0] == "back":
            back(a[1], a[2], reh)
        elif a[0] == "make" and a[1] == "reviewer":
            make_reviewer(a[2], a[3], reh)
        else:
            raise IndexError
    except IndexError:
        sys.exit(__doc__)
