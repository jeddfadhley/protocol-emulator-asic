"""x00b (TICKTOCK): a strict decoder written from SPEC.md alone.

Samples: a list of ints, one per 20 ns (50 MHz); bit 0 is LINE (idle 1).
Decoding follows SPEC.md "Errors" step by step on run lengths; the first
error stops decoding (problems then holds exactly that one error).
Messages decoded before the error are still returned.
"""

WIRES = ["LINE"]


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


def _tick(length):
    if 30 <= length <= 50:
        return 0
    if 68 <= length <= 92:
        return 1
    return None


def _tock(length):
    if 30 <= length <= 50:
        return 1
    if 68 <= length <= 92:
        return 2
    if 108 <= length <= 132:
        return 3
    return None


def crc8(data):
    c = 0xFF
    for byte in data:
        c ^= byte
        for _ in range(8):
            if c & 0x80:
                c = ((c << 1) ^ 0x9B) & 0xFF
            else:
                c = (c << 1) & 0xFF
    return c


def _decode(samples):
    msgs = []
    try:
        runs = _runs(samples)
    except Exception as e:  # noqa: BLE001
        return msgs, [f"bad input: cannot read samples ({e!r})"]
    if not runs:
        return msgs, []
    nr = len(runs)
    if runs[0][0] != 1:
        return msgs, ["run 0: first run is low, must be high (idle)"]
    i = 1  # runs[0] is the leading idle, any length
    while True:
        # step 2: between frames
        if i >= nr:
            return msgs, []
        ln = runs[i][1]
        if i == nr - 1:  # a low run that is the last run
            return msgs, [f"run {i}: message cut off (capture ends low)"]
        if not 220 <= ln <= 260:
            return msgs, [f"run {i}: timing error: expected START 220..260, got {ln}"]
        i += 1
        # step 3: bits
        total = 16  # at least H and R; fixed after bit 7
        k = 0
        val = 0
        while k < total:
            ln = runs[i][1]  # exists: previous low run was not last
            bit = _tick(ln)
            if bit is None:
                if ln >= 900 or i == nr - 1:
                    return msgs, [f"run {i}: message cut off (high run {ln} at bit {k})"]
                return msgs, [f"run {i}: timing error: high run {ln} at bit {k} is not a TICK"]
            if i == nr - 1:
                return msgs, [f"run {i}: message cut off (capture ends at bit {k})"]
            i += 1
            ln = runs[i][1]
            if i == nr - 1:
                return msgs, [f"run {i}: message cut off (capture ends low)"]
            cnt = _tock(ln)
            if cnt is None:
                return msgs, [f"run {i}: timing error: low run {ln} after bit {k} is not a TOCK"]
            if cnt != k % 3 + 1:
                return msgs, [f"run {i}: sequence error: TOCK count {cnt} after bit {k}, "
                              f"expected {k % 3 + 1}"]
            i += 1
            val = (val << 1) | bit
            if k == 7:
                total = 8 * ((val & 0x0F) + 2)
            k += 1
        # step 4: idle after the last TOCK (runs[i] exists: last TOCK not last run)
        ln = runs[i][1]
        if ln < 900:
            return msgs, [f"run {i}: frame too long or gap too short (high run {ln} < 900)"]
        i += 1
        # step 5: CRC
        nb = total // 8
        fb = [(val >> (8 * (nb - 1 - j))) & 0xFF for j in range(nb)]
        if crc8(fb[:-1]) != fb[-1]:
            return msgs, [f"frame ending run {i - 2}: CRC error: got {fb[-1]:#04x}, "
                          f"expected {crc8(fb[:-1]):#04x}"]
        msgs.append({"tag": fb[0] >> 4, "data": fb[1:-1]})


def decode(samples):
    """(messages, problems): see SPEC.md. Never raises."""
    try:
        return _decode(samples)
    except Exception as e:  # noqa: BLE001
        return [], [f"bad input: {e!r}"]
