"""Send every byte through three UART transmitters on the Python reference model and record what a receiver reads.

    python3 docs/site/all_bytes.py           # writes docs/site/uart-all-bytes.json
    python3 docs/site/all_bytes.py --check   # fails if the checked-in file differs

branching: scrolly_branchy.pasm, written for this comparison. balanced: the same with one more wait on the 0 path.
shipped: sw/programs/uart_tx.pasm. The receiver shares the sender's tick rate and looks once in the middle of each bit.
A byte is misread if the value or the stop bit is wrong. Tick 0 is the tick on which `pull` completes.
"""
import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "sw")]
import scrolly_trace as S
from pemu.asm import assemble_file

S.TICKS = 96   # long enough for the latest stop bit
OUT = HERE / "uart-all-bytes.json"


def record():
    src = S.BRANCHY.read_text()
    old, new = "zero:\n    set pins, 0      [4]", "zero:\n    set pins, 0      [5]"
    assert src.count(old) == 1
    with tempfile.TemporaryDirectory() as tmp:
        bal = Path(tmp) / "balanced.pasm"
        bal.write_text(src.replace(old, new))
        programs = {"branching": (assemble_file(str(S.BRANCHY)), 8), "balanced": (assemble_file(str(bal)), 9), "shipped": (None, 8)}
    out = {"note": "Chip reference model; tick 0 = pull completes; start bit falls at tick 1; a reader looks in the middle of each bit", "programs": {}}
    for name, (prog, ticks) in programs.items():
        rows, misread = [], 0
        for byte in range(256):
            r = S.run(byte, prog)
            look = lambda k: r["level"][min(95, int(1 + ticks * k + ticks / 2))]
            read = sum(look(k + 1) << k for k in range(8))
            misread += not (read == byte and look(9) == 1)
            rows.append({"edges": [e for e in r["edges"] if e <= 1 + ticks * 10], "read": read, "stop": look(9)})
        out["programs"][name] = {"ticks_per_bit": ticks, "misread": misread, "bytes": rows}
    return out


if __name__ == "__main__":
    data = record()
    if "--check" in sys.argv:
        assert json.loads(OUT.read_text()) == data, f"{OUT.name} is stale: run python3 docs/site/all_bytes.py"
    else:
        OUT.write_text(json.dumps(data, separators=(",", ":")))
    print({k: v["misread"] for k, v in data["programs"].items()})
