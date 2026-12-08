"""Regression checks using the SPI-loaded RTL pad captures in rtl50/."""
import csv
import io

import pytest

from compare import main, samples
from predict import table
from session import CASES, LAB

RTL = LAB / "rtl50"


@pytest.mark.parametrize("name", CASES)
def test_predictions_and_captures(name):
    out = io.StringIO()
    table(name, out)
    assert out.getvalue() == (LAB / "predicted" / f"{name}.csv").read_text()
    assert main([name, str(RTL / f"{name}-A.csv"), str(RTL / f"{name}-B.csv"), "--tol-ns", "0"]) == 0


def test_sigrok_default_export(tmp_path):
    # Expand actual transition records to sigrok's one-row-per-sample format.
    with (RTL / "dual-A.csv").open() as f:
        changes = {int(row["time_ns"]): [row[ch] for ch in ("D0", "D1", "D2")]
                   for row in csv.DictReader(f)}
    path = tmp_path / "dual.csv"
    with path.open("w", newline="") as f:
        f.write("; Channels (3/3): D0, D1, D2\n; Samplerate: 500 MHz\nlogic,logic,logic\n")
        writer = csv.writer(f)
        for ns in range(0, max(changes) + 1, 2):
            if ns in changes:
                levels = changes[ns]
            writer.writerow(levels)
    assert main(["dual", str(path), str(RTL / "dual-B.csv")]) == 0


@pytest.mark.parametrize(("header", "meta", "step"), [
    ("Time [s],JB3,JB2,JB1", "", "0.000000010"),
    ("Time,D2,D1,D0", "; Channels (3/3): D2,D1,D0\n; Samplerate: 500 MHz\n", "10"),
    ("nanoseconds,logic,logic,logic", "; Channels (3/3): D2,D1,D0\n", "10"),
])
def test_timestamp_units_and_channel_order(header, meta, step):
    rows = list(samples(io.StringIO(f"{meta}{header}\n0,0,0,0\n{step},1,0,0\n")))
    assert rows[-1] == (10.0, ("0", "0", "1"))


def branch_rows(dataset):
    with (RTL / f"branch-{dataset}.csv").open() as f:
        return list(csv.reader(f))


def save(path, rows):
    with path.open("w", newline="") as f:
        csv.writer(f).writerows(rows)
    return str(path)


@pytest.mark.parametrize("fault", ["missing", "extra", "shift", "polarity", "truncated"])
def test_bad_capture_fails(tmp_path, fault):
    rows = branch_rows("A")
    edge = int(rows[3][0])
    if fault == "missing":
        for row in rows[3:]:
            row[3] = "0"
    elif fault == "extra":
        rows[3:3] = [[edge - 12, "1", "1", "0"], [edge - 6, "1", "0", "0"]]
    elif fault == "shift":
        rows[3][0] = str(edge + 10)
    elif fault == "polarity":
        for row in rows[1:]:
            row[3] = str(1 - int(row[3]))
    else:
        rows = rows[:4]  # no end marker
    assert main(["branch", save(tmp_path / "bad.csv", rows)]) == 1


def test_pair_can_fail_when_each_capture_passes(tmp_path, capsys):
    paths = []
    for dataset, offset in (("A", 3), ("B", -3)):
        rows = branch_rows(dataset)
        rows[3][0] = str(int(rows[3][0]) + offset)
        path = save(tmp_path / f"{dataset}.csv", rows)
        assert main(["branch", path, "--dataset", dataset]) == 0
        paths.append(path)
    assert main(["branch", *paths]) == 1
    assert "difference 6.000 ns" in capsys.readouterr().out
