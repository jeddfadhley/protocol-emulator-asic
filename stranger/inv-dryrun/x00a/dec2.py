"""x00a (TRIRUN): a strict decoder written from SPEC.md alone.

Samples: a list of ints, one per 20 ns (50 MHz); bit 0 is LINE (idle 0).
Decoding follows SPEC.md "Errors" step by step on run lengths; the first
error stops decoding (problems then holds exactly that one error).
Messages decoded before the error are still returned.
"""

WIRES = ["LINE"]

VALID_M = (3, 6, 8, 11, 14, 16, 19, 22, 24, 27, 30, 32, 35, 38, 40, 43)


def _runs(samples):
    """List of (level, length) for bit 0 of the samples."""
    b = bytes([s & 1 for s in samples])
    n = len(b)
    runs = []
    i = 0
    while i < n:
        lvl = b[i]
        j = b.find(b"\x00" if lvl else b"\x01", i)
        if j < 0:
            j = n
        runs.append((lvl, j - i))
        i = j
    return runs


def _trit(length):
    if 40 <= length <= 60:
        return 0
    if 65 <= length <= 85:
        return 1
    if 90 <= length <= 110:
        return 2
    return None


def _check(digits):
    s = t = 0
    for d in digits:
        s = (s + d) % 8
        t = (t + s) % 8
    return s, t


def _decode(samples):
    msgs = []
    try:
        runs = _runs(samples)
    except Exception as e:  # noqa: BLE001
        return msgs, [f"bad input: cannot read samples ({e!r})"]
    if not runs:
        return msgs, []
    nr = len(runs)
    if runs[0][0] != 0:
        return msgs, ["run 0: first run is high, must be low (idle)"]
    i = 1  # runs[0] is the leading idle, any length
    while True:
        # step 2: between frames
        if i >= nr:
            return msgs, []
        lvl, ln = runs[i]
        if i == nr - 1:  # a high run that is the last run
            return msgs, [f"run {i}: message cut off (capture ends high)"]
        if not 180 <= ln <= 220:
            return msgs, [f"run {i}: timing error: expected SYNC 180..220, got {ln}"]
        i += 1
        # step 3: pairs
        digits = []
        while True:
            # low run
            lvl, ln = runs[i]  # exists: SYNC was not last
            a = _trit(ln)
            if a is None:
                if ln >= 900 or i == nr - 1:
                    return msgs, [f"run {i}: message cut off (low run {ln} in frame)"]
                return msgs, [f"run {i}: timing error: low run {ln} is not a trit"]
            if i == nr - 1:
                return msgs, [f"run {i}: message cut off (capture ends in frame)"]
            i += 1
            lvl, ln = runs[i]
            if i == nr - 1:
                return msgs, [f"run {i}: message cut off (capture ends high)"]
            b = _trit(ln)
            if b is None:
                return msgs, [f"run {i}: timing error: high run {ln} is not a trit"]
            i += 1
            v = 3 * a + b
            if v == 8:
                break
            digits.append(v)
        # step 4: gap after END (runs[i] exists: END high was not last)
        ln = runs[i][1]
        if ln < 900:
            return msgs, [f"run {i}: gap too short after END ({ln} < 900)"]
        i += 1
        # step 5: check the frame
        if len(digits) < 2:
            return msgs, [f"frame ending run {i - 2}: fewer than 2 digits before END"]
        data, c1, c2 = digits[:-2], digits[-2], digits[-1]
        m = len(data)
        if m not in VALID_M:
            return msgs, [f"frame ending run {i - 2}: invalid digit count m={m}"]
        if (c1, c2) != _check(data):
            return msgs, [f"frame ending run {i - 2}: check mismatch: got C1={c1} C2={c2}, "
                          f"expected {_check(data)}"]
        bits = 0
        for d in data:
            bits = (bits << 3) | d
        nbytes = (3 * m) // 8
        pad = 3 * m - 8 * nbytes
        if bits & ((1 << pad) - 1):
            return msgs, [f"frame ending run {i - 2}: nonzero padding bits"]
        bits >>= pad
        msgs.append([(bits >> (8 * (nbytes - 1 - k))) & 0xFF for k in range(nbytes)])


def decode(samples):
    """(messages, problems): see SPEC.md. Never raises."""
    try:
        return _decode(samples)
    except Exception as e:  # noqa: BLE001
        return [], [f"bad input: {e!r}"]
