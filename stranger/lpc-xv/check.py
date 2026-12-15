"""Run from the repository root with python3 stranger/lpc/check.py."""

import json
from pathlib import Path
import random
import subprocess
import sys

HERE = Path(__file__).resolve().parent
RUNNER = HERE.parent / "kit" / "run_receive.py"
IDLE = (1, 15)


def messages(rng, mode, first_byte):
    items = []
    for i in range(12):
        if mode == "mixed":
            mem = rng.getrandbits(1)
        elif mode in ("alternate", "bytes"):
            mem = i % 2
        else:
            mem = mode == "mem"
        width = 32 if mem else 16
        addr = rng.getrandbits(width)
        if mode == "bytes":
            # Each pair tests the same byte on I/O and memory reads.
            data = (first_byte + i // 2) % 256
        elif mode != "mixed":
            data = rng.getrandbits(8)
            mask = (1 << width) - 1
            if i < 8:
                addr = [0, 0, mask, mask, 0x01234567, 0x89abcdef,
                        0xfedcba98, 0x76543210][i] & mask
                data = [0, 255, 255, 0, 0xa5, 0x5a, 1, 0x80][i]
        else:
            data = rng.getrandbits(8)
        msg = dict(cycle="mem_read" if mem else "io_read", addr=addr, data=data)
        items.append(dict(msg=msg, bits=3 + width + 8))
    return items


def waveform(items, rng, corner=None, timing=None):
    def choose(a, b):
        if corner == "fast":
            return a
        if corner == "slow":
            return b
        return rng.randint(a, b)

    # Symbols present at successive rising edges, including idle clocks.
    symbols = [IDLE] * choose(2, 6)
    for i, item in enumerate(items):
        if i:
            symbols.extend([IDLE] * choose(0, 6))
        msg = item["msg"]
        mem = msg["cycle"] == "mem_read"
        symbols.extend([(0, 0)] * choose(1, 2))
        symbols.append((1, 4 if mem else 0))
        for digit in format(msg["addr"], "08x" if mem else "04x"):
            symbols.append((1, int(digit, 16)))
        data = msg["data"]
        symbols.extend([IDLE, IDLE, (1, 0), (1, data % 16), (1, data // 16), IDLE, IDLE])
    symbols.extend([IDLE] * choose(2, 6))

    # Drive the next frame level while high and the next LAD while low.
    changes = []
    t = 0

    def hold(n, clk, frame, lad):
        nonlocal t
        value = (clk << 23) | (lad << 16) | frame
        if n and (not changes or changes[-1][1] != value):
            changes.append((t, value))
        t += n

    hold(1200, 0, *IDLE)
    for (frame, lad), (new_frame, new_lad) in zip(symbols, symbols[1:] + [IDLE]):
        if timing is None:
            high, low = choose(2, 4), choose(2, 4)
            f, d = choose(1, high - 1), choose(0, low - 1)
        else:
            high, low, f, d = timing
        hold(f, 1, frame, lad)
        hold(high - f, 1, new_frame, lad)
        hold(d, 0, new_frame, lad)
        hold(low - d, 0, new_frame, new_lad)
    changes.append((t, changes[-1][1]))
    return "".join(f"{clock} {value:06x}\n" for clock, value in changes)


def cases():
    for corner in ("fast", "slow"):
        for mode in ("io", "mem", "alternate"):
            yield mode, corner, None, (0, 220)
    for high in range(2, 5):
        for low in range(2, 5):
            for f in range(1, high):
                for d in range(low):
                    yield "bytes", None, (high, low, f, d), (0,)
    for _ in range(32):
        yield "mixed", None, None, (0, 220)


def main():
    output = HERE / "check-output"
    output.mkdir()
    signal = output / "signal.txt"
    truth = output / "messages.json"
    passed = 0
    first_byte = 0
    for seed, (mode, corner, timing, delays) in enumerate(cases()):
        rng = random.Random(seed)
        items = messages(rng, mode, first_byte)
        if mode == "bytes":
            first_byte += len(items) // 2
        signal.write_text(waveform(items, rng, corner, timing))
        truth.write_text(json.dumps(items))
        for delay in delays:
            cmd = [sys.executable, "-B", str(RUNNER), "lpc", str(signal), str(truth)]
            if delay:
                cmd.extend(["--slow", str(delay)])
            result = subprocess.run(cmd, stdout=subprocess.PIPE, text=True)
            if result.returncode or corner:
                print(seed, mode, corner, timing, delay, flush=True)
                print(result.stdout, flush=True)
            result.check_returncode()
            passed += 1
    signal.unlink()
    truth.unlink()
    output.rmdir()
    print(f"{passed} exact lists with host rules OK")


if __name__ == "__main__":
    main()
