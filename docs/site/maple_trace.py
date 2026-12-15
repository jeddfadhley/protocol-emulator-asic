"""Extract the illustrated Maple frame from the same decoder used by the RTL test.

    python3 test/stranger_rtl.py maple_bus
    python3 docs/site/maple_trace.py test/stranger_out/maple_bus.rtl.trace.gz

The small checked-in capture lets Pages build without a simulator or a decoder checkout.
"""
import gzip
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "stranger/maple_bus"))
from attempt import CHANNELS, DECODER, SAMPLERATE
from pemu import sigrok


def capture(path):
    samples = []
    with gzip.open(path, "rt") as stream:
        for line in stream:
            value, count = line.split()
            samples.extend([int(value, 16)] * int(count))

    annotations = sigrok.decode(DECODER, samples, CHANNELS, SAMPLERATE)
    record = json.loads((ROOT / "stranger/results-rule8/test2/maple_bus.rtl.json").read_text())
    if len(samples) != record["clocks"] or sigrok.texts(annotations, "data") != record["want"]:
        raise ValueError("The trace does not match the published Maple run")
    fields = []
    for start, end, _, kind, annotation in annotations:
        if kind != "ann":
            continue
        field, labels = annotation
        if field in {"size", "source", "dest", "command", "data", "checksum"}:
            fields.append(dict(field=field, byte=labels[-1], start=start, end=end))
        if field == "checksum":
            break
    first, last = fields[-1]["start"], fields[-1]["end"]
    pins = {}
    for name, pin in CHANNELS.items():
        changes = []
        for clock in range(first, last + 1):
            level = (samples[clock] >> pin) & 1
            if not changes or changes[-1][1] != level:
                changes.append([clock, level])
        pins[name] = changes
    return dict(seed=record["seed"], fields=fields, pins=pins)


if __name__ == "__main__":
    Path(__file__).with_name("maple-frame.json").write_text(json.dumps(capture(sys.argv[1]), indent=2) + "\n")
