"""Overnight board soak: three-engine lockstep (rotating seeds) + BERT/bridge traffic.
Started with nohup; logs next to this file. Stops after HOURS or 2 consecutive board timeouts."""
import os, re, subprocess, sys, time
D = os.path.dirname(os.path.abspath(__file__))
SW = "<checkout>/sw"  # local path redacted before publishing; otherwise as run
HOURS = float(os.environ.get("SOAK_HOURS", 8))
end = time.time() + HOURS * 3600
LOG = os.path.join(D, "soak.log"); STATUS = os.path.join(D, "status.md"); RAW = os.path.join(D, "raw")
os.makedirs(RAW, exist_ok=True)
c = dict(lock_runs=0, ticks=0, engine_ticks=0, mismatches=0, lock_fail=0, reruns=0,
         bert_runs=0, bits=0, bit_errors=0, checks=0, cmd_errors=0, timeouts=0)
consec_to = 0
def log(s):
    with open(LOG, "a") as f: f.write(time.strftime("%H:%M:%S ") + s + "\n")
def run(args, tag, limit):
    path = os.path.join(RAW, f"{time.strftime('%H%M%S')}_{tag}.log")
    with open(path, "w") as f:
        try:
            p = subprocess.run([sys.executable, "-m", "pemu.fpga"] + args, cwd=SW, stdout=f,
                               stderr=subprocess.STDOUT, timeout=limit)
            rc = p.returncode
        except subprocess.TimeoutExpired:
            rc = "hang"
    return rc, open(path).read()
def timeout_seen(rc, out):
    return rc == "hang" or "timeout: expected" in out or "PEMU not found" in out
last = 0; seed = 100
with open(STATUS, "a") as f:
    f.write(f"# Board soak, started {time.strftime('%Y-%m-%d %H:%M:%S')}, {HOURS} h, pemu-counterparty @ 38eb562b\n\n"
            "| time | lockstep runs | ticks (x3 engines) | mismatches | lockstep FAIL | reruns | BERT bits | bit errors | bridge cmds | cmd errors | timeouts | responsive |\n|---|---|---|---|---|---|---|---|---|---|---|---|\n")
while time.time() < end:
    rc, out = run(["check"], "check", 60); c["checks"] += 1
    to = timeout_seen(rc, out)
    if not to:
        seed += 1
        rc, out = run(["lockstep", "--seed", str(seed), "--programs", "10"], f"lock{seed}", 1200)
        c["lock_runs"] += 1
        m = re.search(r"PASSED: ([\d,]+) ticks, (\d) engines", out)
        if m:
            t = int(m.group(1).replace(",", "")); c["ticks"] += t; c["engine_ticks"] += t * int(m.group(2))
            r = re.search(r"\((\d+) program\(s\) rerun", out); c["reruns"] += int(r.group(1)) if r else 0
        else:
            c["lock_fail"] += 1
            if "FAILED" in out: c["mismatches"] += 1; log(f"lockstep seed {seed} FAILED: {out.strip().splitlines()[-1][:300]}")
        to = timeout_seen(rc, out)
    if not to:
        rc, out = run(["bert", "--bits", "1000000"], "bert", 900); c["bert_runs"] += 1
        m = re.search(r"BERT \w+: ([\d,]+) bits, ([\d,]+) errors", out)
        if m: c["bits"] += int(m.group(1).replace(",", "")); c["bit_errors"] += int(m.group(2).replace(",", ""))
        elif rc != 0: c["cmd_errors"] += 1; log("bert: " + out.strip()[-300:])
        to = timeout_seen(rc, out)
    if to:
        c["timeouts"] += 1; consec_to += 1; log(f"board timeout #{consec_to} (rc={rc})")
        if consec_to >= 2:
            log("2 consecutive board timeouts: stopping"); break
        time.sleep(30)
    else:
        consec_to = 0
    if time.time() - last >= 600 or to:
        last = time.time()
        with open(STATUS, "a") as f:
            f.write(f"| {time.strftime('%H:%M')} | {c['lock_runs']} | {c['ticks']:,} ({c['engine_ticks']:,}) | {c['mismatches']} | "
                    f"{c['lock_fail']} | {c['reruns']} | {c['bits']:,} | {c['bit_errors']} | {c['checks']} | {c['cmd_errors']} | "
                    f"{c['timeouts']} | {'n' if to else 'y'} |\n")
with open(STATUS, "a") as f:
    f.write(f"\nEnded {time.strftime('%H:%M:%S')}: {c}\n")
log("end " + repr(c))
