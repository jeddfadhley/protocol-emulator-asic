"""Run with python3 -B -m unittest discover -s stranger/judge -v."""

import copy
import json
from pathlib import Path
import tempfile
import unittest

if __package__:
    from .gptjudge import verdict
else:
    from gptjudge import verdict


HERE = Path(__file__).resolve().parent
EXAMPLES = HERE.parents[1] / "examples"
INVALID = "NO VALID TEST"


def example(direction):
    data = json.loads((EXAMPLES / f"xuart-{direction}.record.json").read_text())
    # The published JSON contains absolute paths from the original checkout.
    for field in ("ref", "dec2"):
        data[field] = str(EXAMPLES / "xuart" / f"{field}.py")
    return data


class JudgeTests(unittest.TestCase):
    def setUp(self):
        self.tx = example("tx")
        self.rx = example("rx")
        directory = tempfile.TemporaryDirectory(dir=HERE)
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)

    def check(self, data, expected="FAIL", *reasons):
        original = copy.deepcopy(data)
        result = verdict(data)
        self.assertEqual(data, original)
        self.assertEqual(set(result), {"verdict", "why"})
        self.assertEqual(result["verdict"], expected, result)
        self.assertIsInstance(result["why"], list)
        self.assertTrue(all(isinstance(r, str) and r for r in result["why"]))
        self.assertEqual(bool(result["why"]), expected != "PASS")
        for reason in reasons:
            self.assertIn(reason, "\n".join(result["why"]))
        return result

    def decoder(self, data, field, body):
        path = self.folder / (field + ".py")
        path.write_text(body)
        data[field] = str(path)

    def test_examples(self):
        self.check(self.tx, "PASS")
        self.check(self.rx, "PASS")

    def test_wrong_order_and_wrong_values(self):
        self.tx["messages"].reverse()
        self.check(self.tx, "FAIL", "ref", "dec2")
        self.rx["returned"][0] ^= 1
        self.check(self.rx, "FAIL", "returned")
        self.rx["returned"] = self.rx["messages"][::-1]
        self.check(self.rx)
        self.rx["returned"] = None
        self.check(self.rx)
        self.rx["messages"].reverse()
        self.rx["returned"] = self.rx["messages"].copy()
        self.check(self.rx, INVALID, "ref", "dec2")

    def test_send_budgets_are_per_call(self):
        tx = self.tx
        tx["payload_bits"][:3] = [0, 1, 9]
        phases = tx["host"]["phases"]
        for p, limit in zip(phases, [4, 5, 6]):
            p["writes"] = limit
        phases[-1]["writes"] = 4
        self.check(tx, "PASS")
        for i in [0, 1, 2, -1]:
            phases[i]["writes"] += 1
            self.check(tx, "FAIL", phases[i]["phase"])
            phases[i]["writes"] -= 1
        phases.pop()
        self.check(tx, "PASS")
        phases.pop()
        self.check(tx, "FAIL", "phases")

    def test_phase_order_and_finish(self):
        phases = self.tx["host"]["phases"]
        for bad in (phases[::-1], phases + phases[-1:], phases[:1] + phases[:-2],
                    phases[:-2] + phases[-1:], [], {}, [None]):
            self.tx["host"]["phases"] = bad
            self.check(self.tx, "FAIL", "phases")
        self.tx["host"]["phases"] = phases
        for bad in [True, -1, 0.0, "0", None]:
            phases[3]["writes"] = bad
            self.check(self.tx, "FAIL", "writes")

    def test_receive_budgets_round_each_payload_up(self):
        self.rx["payload_bits"] = [0, 1, 7, 8, 9, 15, 16, 17, 24]
        w = 4 * 9 + 0 + 1 + 1 + 1 + 2 + 2 + 2 + 3 + 3
        host = self.rx["host"]
        host.update(reads=4*w + 64, writes=w + 16)
        self.check(self.rx, "PASS")
        for field in host:
            host[field] += 1
            self.check(self.rx, "FAIL", field)
            host[field] -= 1
        host["reads"] += 1
        host["writes"] += 1
        self.check(self.rx, "FAIL", "reads", "writes")
        host.update(reads=False, writes=-1)
        self.check(self.rx, "FAIL", "reads", "writes")

    def test_bench_events_and_multiple_faults(self):
        for data in self.tx, self.rx:
            data["bench_events"] = ["forbidden pin access", "setup timed out"]
            self.check(data, "FAIL", "forbidden pin access", "setup timed out")
        self.tx["host"]["phases"][2]["writes"] = 6
        self.tx["host"]["phases"][-1]["writes"] = 5
        self.tx["clocks"] = 16_000_001
        self.tx["messages"].reverse()
        self.check(self.tx, "FAIL", "send #2", "finish", "clocks", "setup timed out",
                   "ref", "dec2")
        self.rx["returned"] = []
        self.rx["host"].update(reads=1000, writes=1000)
        self.rx["signal"]["length"] += 1
        self.check(self.rx, INVALID, "returned", "reads", "writes", "setup timed out",
                   "sum")

    def test_clock_boundaries(self):
        tx = self.tx
        n = tx["capture"]["length"]
        for clocks in [n, 16_000_000]:
            tx["clocks"] = clocks
            self.check(tx, "PASS")
        for clocks in [n-1, 16_000_001]:
            tx["clocks"] = clocks
            self.check(tx)
        n = self.rx["signal"]["length"] + 2000
        for clocks in (n, n + 4_000_000):
            self.rx["clocks"] = clocks
            self.check(self.rx, "PASS")
        for clocks in (n-1, n + 4_000_001):
            self.rx["clocks"] = clocks
            self.check(self.rx)

    def test_cut_observation_window(self):
        wave = self.tx["capture"]
        delta = wave["length"] - 100_000
        wave["runs"][-1][1] -= delta
        wave["length"] -= delta
        self.check(self.tx, "PASS")
        wave["runs"][-1][1] -= 1
        wave["length"] -= 1
        self.check(self.tx, "FAIL", "100,000")

    def test_infeasible_expansion(self):
        for data, key, status in [(self.tx, "capture", "FAIL"), (self.rx, "signal", INVALID)]:
            length = 10**30
            data[key].update(length=length, runs=[[1, length]])
            data["clocks"] = length + 2000
            self.check(data, status)

    def test_cut_frame_and_stretch_with_valid_run_lengths(self):
        for direction, key, status in [("tx", "capture", "FAIL"), ("rx", "signal", INVALID)]:
            for damage in ("cut", "stretch"):
                data = example(direction)
                wave = data[key]
                if damage == "cut":
                    wave["runs"].pop()  # remove the last stop bit and everything after
                else:
                    for run in wave["runs"]:
                        run[1] *= 2
                n = sum(count for _, count in wave["runs"])
                data["clocks"] += n - wave["length"]
                wave["length"] = n
                self.check(data, status, "ref", "dec2")

    def test_rle_structure_and_bounds(self):
        for base, key, status in [(self.tx, "capture", "FAIL"), (self.rx, "signal", INVALID)]:
            for field in ("length", "wires", "runs"):
                data = copy.deepcopy(base)
                del data[key][field]
                self.check(data, status, field)
            for pair in [[0, 0], [1, -2], [1, True], [1, 10**30], [1], None, {},
                         [2, 1], [-1, 2], [False, 1], [1.0, 2]]:
                data = copy.deepcopy(base)
                data[key]["runs"][0] = pair
                self.check(data, status, "runs")
            for changes in ({"wires": 2}, {"length": 1}, {"runs": "bad"}):
                data = copy.deepcopy(base)
                data[key].update(changes)
                self.check(data, status)
            wave = base[key]
            value, count = wave["runs"][0]
            wave["runs"][:1] = [[value, 1], [value, count-1]]
            self.check(base, "PASS")
            wave["runs"].append([0, 0])
            self.check(base, status, "count")

    def test_required_fields(self):
        for base in (self.tx, self.rx):
            for field in base:
                with self.subTest(field=field, direction=base["direction"]):
                    data = copy.deepcopy(base)
                    del data[field]
                    unproven = base is self.rx and field in ("ref", "dec2", "signal", "messages")
                    self.check(data, INVALID if unproven else "FAIL", field)
            for key in base["host"]:
                data = copy.deepcopy(base)
                del data["host"][key]
                self.check(data, "FAIL", key)
        for key in ["phase", "writes"]:
            data = copy.deepcopy(self.tx)
            del data["host"]["phases"][1][key]
            self.check(data, "FAIL", key)

    def test_malformed_records(self):
        for bad in (None, {}, [], "tx", 1, True):
            self.check(bad)
        for field, bad in [
            ("format", True), ("format", 2), ("direction", []), ("clocks", 1.0),
            ("bench", None), ("host", []), ("bench_events", ""), ("bench_events", [None]),
            ("wires", 0), ("payload_bits", [8]*8), ("payload_bits", [8]*10),
            ("payload_bits", [8]*8 + [-1]), ("payload_bits", [8]*8 + [True]),
        ]:
            data = copy.deepcopy(self.rx)
            data[field] = bad
            self.check(data, "FAIL", field)

    def test_raising_or_rejecting_decoder(self):
        for base, status in [(self.tx, "FAIL"), (self.rx, INVALID)]:
            for field in ("ref", "dec2"):
                for body in [
                    'raise ImportError("broken")',
                    'def decode(samples): raise ValueError("oops")',
                    'def decode(samples): raise SystemExit(1)',
                    'def decode(samples): return [], []',
                    'def decode(samples): return None',
                    f'def decode(samples): return {base["messages"]!r}, None',
                    f'def decode(samples): return {base["messages"]!r}, ["bad edge"]',
                ]:
                    data = copy.deepcopy(base)
                    self.decoder(data, field, body)
                    self.check(data, status, field)
            data = copy.deepcopy(base)
            data["dec2"] = data["ref"]
            self.check(data, status, "distinct")
            data["ref"] = str(self.folder / "nonexistent.py")
            self.check(data, status, "ref")

    def test_independent_decoder_diagnostics(self):
        self.decoder(self.rx, "ref", "def decode(samples): raise RuntimeError()")
        self.decoder(self.rx, "dec2", 'def decode(samples): return [], ["bad frame"]')
        self.check(self.rx, INVALID, "ref", "RuntimeError", "dec2", "in order", "bad frame")
        del self.rx["messages"]
        self.check(self.rx, INVALID, "messages", "RuntimeError", "bad frame")

    def test_independent_inputs_multiple_wires_and_exact_json(self):
        rx = self.rx
        rx["wires"] = 2
        rx["signal"] = {"wires": 2, "length": 4, "runs": [[1, 1], [3, 2], [2, 1]]}
        for n in [7, 8, 16, 17]:
            rx["payload_bits"] = [1] * n
            rx["messages"] = [{"a": [1, False], "b": i} for i in range(n)]
            rx["returned"] = [{"b": i, "a": [1, False]} for i in range(n)]
            for field in ("ref", "dec2"):
                self.decoder(rx, field, f"""
used = False
def decode(samples):
    global used
    if used or samples != [1, 3, 3, 2]:
        raise RuntimeError()
    used = True
    samples.clear()
    return {rx["messages"]!r}, []
""")
            self.check(rx, "PASS" if 8 <= n <= 16 else "FAIL")
            if n == 8:
                for wrong in [True, 1.0, "1"]:
                    rx["returned"][0]["a"][0] = wrong
                    self.check(rx, "FAIL", "returned")
                rx["returned"][0]["a"] = [1, 0]
                self.check(rx, "FAIL", "returned")


if __name__ == "__main__":
    unittest.main()
