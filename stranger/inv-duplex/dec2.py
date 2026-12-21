"""Strict TALLYHOP capture decoder written from SPEC.md alone.

Samples: a list of ints, one per 20 ns (50 MHz); bit k is wire k (the
order of SPEC.md, "Wires"). Standard library only. Keep it fast: work on
run lengths (a capture has up to 4,000,000 samples).
"""

WIRES = ["LINE"]


def _runs(samples):
    """Lengths alternating high, low, ... with a zero initial high if needed."""
    level = 1
    start = end = 0
    for end, sample in enumerate(samples, 1):
        bit = sample & 1
        if bit != level:
            yield end - 1 - start
            start = end - 1
            level = bit
    yield end - start


def _bursts(samples):
    """Yield preceding gap, mark, data lengths and following high (None if cut)."""
    lengths = _runs(samples)
    gap = next(lengths)
    for mark in lengths:
        data = []
        for i, length in enumerate(lengths):
            if i % 2 == 0 and length >= 600:
                yield gap, mark, data, length
                gap = length
                break
            # Keep one excess run to signal overflow even on very long noise.
            if i < 37:
                data.append(length)
        else:
            yield gap, mark, data, None


def _digits(data):
    previous = 0
    digits = []
    for length in data:
        k = (length - 100 + 30) // 60
        if not 0 <= k <= 4 or abs(length - (100 + 60 * k)) > 20 or k == previous:
            return None
        digits.append((k - previous - 1) % 5)
        previous = k
    return digits


def _number(digits):
    value = 0
    for d in digits:
        value = value * 4 + d
    return value


def _check(digits, value, modulus):
    for d in digits:
        value = (value * 37 + d + 1) % modulus
    return value


def _ask(data, cut):
    """Return state, request, try and received C (needed even for bad-check)."""
    malformed = ("malformed", None, None, None)
    if cut or len(data) not in range(12, 37, 4):
        return malformed
    digits = _digits(data)
    if digits is None:
        return malformed
    c = _number(digits[-5:])
    if _check(digits[:-5], 1, 1021) != c:
        return "bad-check", None, None, c
    if digits[0] == 3:
        return malformed
    request = {
        "tag": _number(digits[1:3]),
        "data": [_number(digits[i:i + 4]) for i in range(3, len(digits) - 5, 4)],
    }
    return "good", request, digits[0], c


def _reply(entry, c, gap, mark, data, cut, problems):
    """Attach the first non-ASK burst to its ASK and return whether it won."""
    entry["reply"] = {"kind": "bad"}
    if entry["state"] == "malformed":
        problems.append("unallowed")
        return False
    if gap < 1000:
        problems.append("early")
    elif gap > 5000:
        problems.append("late")
    if cut:
        return False

    if abs(mark - 900) <= 35 and len(data) == 4 and _digits(data) == [3, 1, 2, 0]:
        entry["reply"] = {"kind": "no"}
        if entry["state"] == "good":
            problems.append("unallowed")
        return False

    digits = _digits(data) if abs(mark - 700) <= 35 and len(data) == 10 else None
    if digits is None:
        problems.append("malformed")
    elif _check(digits[:6], c, 251) != _number(digits[6:]):
        problems.append("reply-check")
    else:
        total = _number(digits[:6])
        entry["reply"] = {"kind": "yes", "total": total}
        if entry["state"] == "bad-check":
            problems.append("unallowed")
        elif total != sum(entry["request"]["data"]):
            problems.append("wrong-total")
        else:
            return 1000 <= gap <= 5000
    return False


def _decode(samples):
    exchanges = []
    problems = []
    k = 0
    message = None
    c = None
    won = False
    # An entry is open exactly when the preceding burst was an ASK.
    previous_ask = False
    final_high = None
    for gap, mark, data, high in _bursts(samples):
        if gap == 0:
            problems.append("start-low")
        cut = high is None
        if cut:
            problems.append("cut")
            if not data:
                return exchanges, problems

        is_ask = gap > 0 and abs(mark - 500) <= 35
        if is_ask:
            if exchanges:
                k = 0 if won or k == 2 else k + 1
            won = False
            if final_high is not None:
                if gap < (8000 if previous_ask else 2000):
                    problems.append("gap-short")
                if k > 0 and gap > 16000:
                    problems.append("retry-late")

            state, request, attempt, c = _ask(data, cut)
            if state == "malformed" and not cut:
                problems.append("malformed")
            if state == "good":
                if attempt != k:
                    problems.append("try-order")
                    k = attempt
                elif k > 0 and message is not None and request != message:
                    problems.append("repeat-differs")
                message = request
            elif k == 0:
                message = None
            exchanges.append({"state": state, "request": request,
                              "try": attempt, "reply": None})
        elif previous_ask:
            won = _reply(exchanges[-1], c, gap, mark, data, cut, problems)
        else:
            problems.append("stray")

        previous_ask = is_ask
        final_high = high

    if final_high is not None:
        if previous_ask and final_high <= 5000:
            problems.append("cut")
        if exchanges and not won and k < 2 and final_high > 16000:
            problems.append("retry-late")
    return exchanges, problems


def decode(samples):
    """(exchanges, problems): the exchange entries in their JSON form (SPEC.md,
    "Request, reply, outcome, exchange"), in order; problems lists every error the spec names,
    empty only if the whole capture is valid. Must not raise on any input
    (an input it cannot make sense of is a problem)."""
    try:
        return _decode(samples)
    except Exception:
        # An unreadable sample stream is outside the list-of-ints contract.
        return [], ["malformed"]
