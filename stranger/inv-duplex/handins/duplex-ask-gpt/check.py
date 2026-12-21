"""Check the planned captures and runner results. Run in this directory."""
import json
import re
import sys
from pathlib import Path


def value(ds):
    return int("".join(str(d) for d in ds), 4)


def residue(ds, seed, modulus):
    # Evaluate as a polynomial, independently of peer.py.
    return (seed*37**len(ds) +
            sum((d+1)*37**i for i, d in enumerate(ds[::-1]))) % modulus


def symbols(widths):
    k = [0]
    for w in widths:
        choices = [i for i in range(5) if abs(w - (100 + i*60)) <= 20]
        assert len(choices) == 1 and choices[0] != k[-1], widths
        k.extend(choices)
    return [(v-u) % 5 - 1 for u, v in zip(k, k[1:])]


def capture(path, start, end):
    prev = 1
    edges = []
    for line in Path(path).read_text().splitlines():
        t, w = line.split()
        level = int(w, 16) & 1
        if prev != level:
            edges.append(int(t))
            prev = level
    assert edges[0] > start and edges[0] >= 2000 and prev == 1
    assert end - edges[-1] > 5000
    bursts = []
    last = start
    for start_low, end_low in zip(edges[::2], edges[1::2]):
        h = start_low - last
        if not bursts or h >= 600:
            bursts.append((h, []))
        else:
            bursts[-1][1].append(h)
        bursts[-1][1].append(end_low - start_low)
        last = end_low
    return iter(bursts)


def validate(test, trace, log, probes=False):
    report = Path(log).read_text()
    assert "host rule: OK" in report
    end, start = map(int, re.search(r"(\d+) clocks; setup\(\) returned at clock (\d+)", report).groups())
    actual = [json.loads(v) for v in re.findall("returned: (.*)", report)]
    bursts = capture(trace, start, end)
    expected = []
    gaps = {"after ASK": [], "after reply": [], "reply": [], "new": []}
    min_gap = 2000
    for entry in json.loads(Path(test).read_text())["msgs"]:
        msg = entry["msg"]
        total = sum(msg["data"])
        for i, mode in enumerate(entry["plan"]):
            g, ask = next(bursts)
            assert g >= min_gap, (g, ask)
            if i:
                assert g <= 16000
                gaps["after ASK" if min_gap == 8000 else "after reply"].append(g)
            else:
                gaps["new"].append(g)
            assert ask[0] == 500 and len(ask) == 9 + 4*len(msg["data"])
            ds = symbols(ask[1:])
            assert ds[0] == i and value(ds[1:3]) == msg["tag"]
            assert [value(ds[j:j+4]) for j in range(3, len(ds)-5, 4)] == msg["data"]
            c = value(ds[-5:])
            assert (residue(ds[:-5], 1, 1021) != c) == bool(mode.get("noise"))
            result = "silent"
            min_gap = 8000
            if mode.get("silent"):
                continue
            gap, answer = next(bursts)
            gaps["reply"].append(gap)
            assert gap == mode["gap"]
            min_gap = 2000
            if probes:
                # The injected invalid cases intentionally violate the wire limits.
                if (not 970 <= gap <= 5200 or mode.get("wrong") or mode.get("corrupt")
                        or mode.get("extra") or mode.get("short")
                        or abs(mode.get("offsets", [0])[0]) > 65
                        or any(abs(v) > 30 for v in mode.get("offsets", [])[1:])):
                    continue
            else:
                assert 1000 <= gap <= 5000
                rd = symbols(answer[1:])
                if mode.get("noise"):
                    assert abs(answer[0]-900) <= 35 and rd == [3, 1, 2, 0]
                else:
                    assert abs(answer[0]-700) <= 35 and len(rd) == 10
                    assert value(rd[:6]) == total
                    assert residue(rd[:6], c, 251) == value(rd[6:])
            result = "refused" if mode.get("noise") else "ok"
            if result == "ok":
                assert i+1 == len(entry["plan"])
        assert result == "ok" or i == 2
        expected.append(dict(result=result, tries=i+1))
        if result == "ok":
            expected[-1]["total"] = total
    assert next(bursts, None) is None
    assert expected == actual, (expected, actual)
    print(trace, len(actual), "messages,", sum(o["tries"] for o in actual), "attempts")
    for kind, samples in gaps.items():
        if samples:
            print(kind, len(samples), min(samples), max(samples))


if __name__ == "__main__":
    validate(*sys.argv[1:4], probes="--probes" in sys.argv)
