"""Judge a single format-1 bench record. Decoder paths are trusted Python code."""

from itertools import repeat
from math import isfinite
from pathlib import Path
from runpy import run_path


TX_CLOCK_LIMIT = 16_000_000


def _count(value):
    return type(value) is int and value >= 0


def _positive(value):
    return _count(value) and value > 0


def _name(value):
    return type(value) is str and bool(value.strip())


def _same_json(a, b):
    """Compare JSON trees without Python's True == 1 == 1.0 coercions."""
    if type(a) is not type(b):
        return False
    if type(a) is list:
        return len(a) == len(b) and all(_same_json(x, y) for x, y in zip(a, b))
    if type(a) is dict:
        return a.keys() == b.keys() and all(
            type(k) is str and _same_json(a[k], b[k]) for k in a
        )
    if type(a) is float:
        return isfinite(a) and a == b
    return a is None or (type(a) in (str, int, bool) and a == b)


def _budgets(record, size, why):
    bits = record.get("payload_bits")
    if type(bits) is not list:
        why.append("payload_bits must be a list")
        return []
    if size is not None and len(bits) != size:
        why.append("payload_bits must have one count per message")
    limits = []
    for i, n in enumerate(bits):
        if _count(n):
            limits.append((n + 7) // 8 + 4)
        else:
            why.append(f"payload_bits[{i}] must be a nonnegative integer")
            limits.append(None)
    return limits


def _send_host(host, size, limits, why):
    phases = host.get("phases")
    if type(phases) is not list:
        why.append("host.phases must be a list")
        return

    sends = {f"send #{i}": limit for i, limit in enumerate(limits)}
    if size is not None:
        expected = [f"send #{i}" for i in range(size)]
        names = [p.get("phase") if type(p) is dict else None for p in phases]
        if names != expected and names != expected + ["finish"]:
            why.append(f"host.phases must contain {size} sends numbered from 0 "
                       "in order, optionally followed by one finish")

    for i, entry in enumerate(phases):
        where = f"host.phases[{i}]"
        if type(entry) is not dict or not _name(entry.get("phase")):
            why.append(f"{where} must be an object with a phase name")
            if type(entry) is not dict:
                continue
        phase = entry.get("phase")
        writes = entry.get("writes")
        limit = None
        if type(phase) is str:
            limit = 4 if phase == "finish" else sends.get(phase)
        if not _count(writes):
            why.append(f"{where}.writes must be a nonnegative integer")
        elif limit is not None and writes > limit:
            why.append(f"{where} ({phase}) used {writes} writes, limit {limit}")


def _receive_host(record, host, messages, size, limits, why):
    returned = record.get("returned")
    if type(returned) is not list:
        why.append("returned must be a list from receive()")
    elif size is not None and not _same_json(returned, messages):
        why.append("returned does not match messages exactly in order")

    w = sum(limits) if len(limits) == size and None not in limits else None
    for field, multiplier, extra in (("reads", 4, 64), ("writes", 1, 16)):
        count = host.get(field)
        if not _count(count):
            why.append(f"host.{field} must be a nonnegative integer")
        elif w is not None:
            limit = multiplier * w + extra
            if count > limit:
                why.append(f"host.{field} is {count}, limit {limit}")


def _check_runs(wave, key, wires, errors):
    """Validate before allocating the sample list, including the actual total."""
    if type(wave) is not dict:
        errors.append(f"{key} must be a run-length coded object")
        return
    width = wave.get("wires")
    if not _positive(width):
        errors.append(f"{key}.wires must be a positive integer")
    elif _positive(wires) and width != wires:
        errors.append(f"{key}.wires disagrees with wires")
    length = wave.get("length")
    if not _positive(length):
        errors.append(f"{key}.length must be a positive integer")
    runs = wave.get("runs")
    if type(runs) is not list:
        errors.append(f"{key}.runs must be a list")
        return
    total = 0
    for i, pair in enumerate(runs):
        where = f"{key}.runs[{i}]"
        if type(pair) is not list or len(pair) != 2:
            errors.append(f"{where} must be [value, count]")
            continue
        value, count = pair
        if not _count(value) or (_positive(width) and value.bit_length() > width):
            errors.append(f"{where} has an invalid wire value")
        if not _positive(count):
            errors.append(f"{where} must have a positive integer count")
        else:
            total += count
    if _positive(length) and total != length:
        errors.append(f"{key}.runs counts do not sum to {key}.length")


def _check_time(tx, clocks, length, why):
    if tx:
        if _count(clocks) and clocks > TX_CLOCK_LIMIT:
            why.append("run exceeds 16,000,000 clocks")
        if _positive(length):
            if length > TX_CLOCK_LIMIT:
                why.append("capture alone exceeds the whole-run clock limit")
            if length < 100_000:
                why.append("capture is shorter than the 100,000-clock observation period")
            if _count(clocks) and length > clocks:
                why.append("capture is longer than the whole run")
    elif _positive(length) and _count(clocks):
        # The record has no split between setup and time after playback.
        overhead = clocks - length - 2_000
        if overhead < 0:
            why.append("clocks cannot cover the 2,000-clock delay and the full signal")
        elif overhead > 4_000_000:
            why.append("combined setup and post-signal time exceeds 4,000,000 clocks")


def _decoder_paths(record, errors):
    paths = {}
    for key in ("ref", "dec2"):
        path = record.get(key)
        try:
            if not _name(path) or not Path(path).is_file():
                errors.append(f"{key} must name a decoder file")
                continue
            paths[key] = Path(path)
        except (OSError, ValueError):
            errors.append(f"{key} has an invalid decoder path")
    if len(paths) == 2:
        try:
            if paths["ref"].samefile(paths["dec2"]):
                errors.append("ref and dec2 must be two distinct decoder files")
        except OSError:
            errors.append("cannot verify decoder file identities")
    return paths


def _decode(paths, wave, messages, errors):
    for key, path in paths.items():
        try:
            # Fresh module and fresh list per decoder, including on repeated runs.
            decoder = run_path(str(path))["decode"]
            samples = []
            for value, count in wave["runs"]:
                samples.extend(repeat(value, count))
            result = decoder(samples)
            del samples
            if type(result) not in (tuple, list) or len(result) != 2:
                errors.append(f"{key} did not return a (messages, problems) pair")
                continue
            decoded, problems = result
            if messages is not None and not _same_json(decoded, messages):
                errors.append(f"{key} did not decode exactly messages in order")
            if len(problems):
                errors.append(f"{key} reported problems: {problems!r}")
        except BaseException as exc:
            # Even SystemExit in module code or decode() rejects only this decoder.
            errors.append(f"{key} decoder failed ({type(exc).__name__})")


def _judge(record, why, proof):
    if type(record) is not dict:
        why.append("record must be a JSON object")
        return
    if type(record.get("format")) is not int or record["format"] != 1:
        why.append("format must be the integer 1")
    for field in ("handin", "protocol", "bench"):
        if not _name(record.get(field)):
            why.append(f"{field} must be a nonempty name")
    events = record.get("bench_events")
    if type(events) is not list:
        why.append("bench_events must be a list")
    else:
        for i, event in enumerate(events):
            if type(event) is str:
                why.append(f"bench_events[{i}]: {event}")
            else:
                why.append(f"bench_events[{i}] must be a string")

    clocks = record.get("clocks")
    if not _count(clocks):
        why.append("clocks must be a nonnegative integer")
    wires = record.get("wires")
    if not _positive(wires):
        why.append("wires must be a positive integer")
    messages = record.get("messages")
    size = None
    # Check that every target value is in the domain of exact JSON equality.
    if type(messages) is not list or not _same_json(messages, messages):
        proof.append("messages must be a list of JSON messages")
        messages = None
    else:
        size = len(messages)
        if not 8 <= size <= 16:
            why.append("test must contain 8 to 16 messages")
    limits = _budgets(record, size, why)
    host = record.get("host")
    if type(host) is not dict:
        why.append("host must be an object")
        host = {}

    paths = _decoder_paths(record, proof)
    direction = record.get("direction")
    if direction not in ("tx", "rx"):
        why.append("direction must be tx or rx")
        return
    tx = direction == "tx"
    if tx:
        _send_host(host, size, limits, why)
    else:
        _receive_host(record, host, messages, size, limits, why)

    key = "capture" if tx else "signal"
    wave = record.get(key)
    wave_errors = []
    _check_runs(wave, key, wires, wave_errors)
    proof.extend(wave_errors)
    length = wave.get("length") if type(wave) is dict else None
    _check_time(tx, clocks, length, why)
    if not wave_errors and (not tx or length <= TX_CLOCK_LIMIT):
        _decode(paths, wave, messages, proof)


def verdict(record):
    """Return all observed failures. An unproven RX stimulus takes precedence."""
    why, proof = [], []
    try:
        _judge(record, why, proof)
    except BaseException as exc:
        why.append(f"could not validate record ({type(exc).__name__})")
    if proof and type(record) is dict and record.get("direction") == "rx":
        status = "NO VALID TEST"
    else:
        status = "FAIL" if why or proof else "PASS"
    return {"verdict": status, "why": why + proof}
