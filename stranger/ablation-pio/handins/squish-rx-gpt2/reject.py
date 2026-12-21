"""Exercise the [] invalid-capture convention with a valid prefix."""

import subprocess
import sys

from generate import HERE, lengths, write


def nominal(message):
    return [5 * n for n in lengths(message)]


def check(name, spacings, gap=250, tail=250, idle=0, slow=0):
    # Without rejection, the first frame would be returned too.
    t = 0
    level = idle << 16
    changes = [(0, level)]
    for d in [1] + nominal([180]) + [gap] + spacings:
        t += d
        level ^= 1 << 16
        changes.append((t, level))
    changes.append((t + tail, level))
    write(changes, [])
    cmd = [sys.executable, "stranger/kit/pio_check.py", "stranger/kit/run_receive.py",
           "squish-rx", HERE / "signal.txt", HERE / "messages.json", "--slow", str(slow)]
    result = subprocess.run(cmd, text=True, stdout=subprocess.PIPE)
    if result.returncode:
        raise AssertionError(f"{name}, idle={idle}, slow={slow}\n{result.stdout}")
    print(f"rejected {name}, idle={idle}, slow={slow}")


if __name__ == "__main__":
    frame = nominal([180])
    for idle in (0, 1):
        for early in (1, 12, 16, 24, 38):
            check("early flip " + str(early), [early, 60 - early] + frame[1:], idle=idle)
        for delta in (-2, 2):
            check("off by " + str(delta), [60 + delta] + frame[1:], idle=idle)
        for gap in (82, 83, 123, 248, 249):
            check("gap " + str(gap), frame, gap=gap, idle=idle)
        for slow in (0, 220):
            check("truncated", frame, tail=249, idle=idle, slow=slow)
    check("lone flip", [])
    check("only reference", [60])
    check("short byte", frame[:-1])
    check("extra bit", frame + [65])
    check("bad reference", [55] + frame[1:])
    check("bad delta", [60, 70] + frame[2:])
    check("missing snap", nominal([240])[:-1])
    check("bad snap", nominal([255])[:-1] + [65])
    check("too long", nominal([0x55] * 17))
