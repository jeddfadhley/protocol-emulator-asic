"""Check the two isolated cocotb runs for one corner and print summary.md."""
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

out, corner = Path(sys.argv[1]), sys.argv[2]
first = {"tb.user_project." + line.split()[0] for line in (out / "first_stage.tsv").read_text().splitlines()}
x_error = "Cannot convert Logic('X') to int"


def result(variant, log):
    rc = int((out / f"{variant}.rc").read_text())
    try:
        cases = ET.parse(out / f"{variant}.xml").iter("testcase")
        ran = [tc for tc in cases if tc.find("skipped") is None]
    except (FileNotFoundError, ET.ParseError):
        return "INVALID (missing or broken XML)"
    if len(ran) != 1 or ran[0].get("name") != "test_reflex_latency_band":
        return "INVALID (wrong test selection)"
    tc = ran[0]
    if tc.find("error") is not None:
        return "ERROR"
    failure = tc.find("failure")
    if failure is None:
        return "PASS" if rc == 0 else "ERROR (make failed)"
    if rc and failure.get("error_msg") == x_error and "dut.uo_out.value[out_bit]" in log:
        return "FAIL (X on uo_out)"
    return "FAIL (other)"


print(f"## Reflex latency, {corner}")
ok = True
for variant in ("control", "edited"):
    log = (out / f"{variant}.log").read_text(errors="replace")
    status = result(variant, log)
    band = re.search(r"reflex: .*?IN to OUT .*?\(band .*?\)", log)
    loaded = log.count("SRAM timing loaded")
    violations = [s for s in log.splitlines() if "Timing violation" in s or "SRAM timing violation" in s]
    (out / f"viol_{variant}.txt").write_text("".join(s + "\n" for s in violations))
    print(f"\n### {variant} — {status}\n")
    print(band[0] if band else "No latency band printed.")
    print(f"\n{loaded} SRAMs loaded, {len(violations)} timing violations.")
    ok &= loaded == 4
    # The pinned test asserts both bounds on the width and the minimum latency.
    if variant == "edited":
        ok &= status == "PASS" and band is not None
    else:
        ok &= status == "FAIL (X on uo_out)"
    for line in violations:
        scope = re.search(r"scope=(\S+)", line)
        allowed = scope is not None and scope[1] in first
        print(f"- {'first stage' if allowed else 'FAIL'} `{line}`")
        ok &= allowed

print(f"\n**{corner} verdict — {'PASS' if ok else 'FAIL'}**")
sys.exit(0 if ok else 1)
