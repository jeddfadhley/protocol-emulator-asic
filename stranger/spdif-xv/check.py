"""Run the local S/PDIF model sweep from the repository root."""

import subprocess
import sys
from pathlib import Path

folder = Path(__file__).resolve().parent
signal, messages = folder / "SIGNAL.txt", folder / "MSGS.json"
nominal = 50e6 / 6144000
rates = [8.13, nominal / 1.001, 8.135, nominal, 8.145, nominal / 0.999, 8.15]
patterns = ["zero", "ones", "mixed", "random"]
jitters = ["none", "early", "late", "random"]


def sweep():
    widths = set()
    frames = runs = 0
    for i, ui in enumerate(rates):
        for j, jitter in enumerate(jitters):
            pattern = patterns[(i + j) % 4]
            count = 10 + (i + 2 * j) % 7
            idle = [1000, 1500, 1234, 1345][j]
            seed = 100 + 4 * i + j
            print(f"{ui:.8f} UI clocks, {count} frames, {pattern}, {jitter}, seed {seed}",
                  end=" ", flush=True)
            subprocess.run([sys.executable, str(folder / "sender.py"), "--ui", str(ui),
                            "--idle", str(idle), "--count", str(count), "--seed", str(seed),
                            "--jitter", jitter, "--pattern", pattern,
                            "--tail", "500" if j == 3 else "1"], check=True)
            times = [int(line.split()[0]) for line in signal.read_text().splitlines()][1:-1]
            widths.update(b - a for a, b in zip(times, times[1:]))
            for delay in (0, 220):
                result = subprocess.run([sys.executable, "stranger/kit/run_receive.py", "spdif",
                                         str(signal), str(messages), "--slow", str(delay)],
                                        stdout=subprocess.PIPE, text=True)
                if result.returncode:
                    print(result.stdout)
                    result.check_returncode()
                runs += 1
                frames += count
            print("OK")
    print(f"{runs} runs, {frames} frames, observed pulse widths {sorted(widths)}")


if __name__ == "__main__":
    sweep()
