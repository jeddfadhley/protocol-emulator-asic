"""Generates quarun_rx.pasm (development tool; the hand-in is the .pasm it writes).

    python3 stranger/f04a/gen_pasm.py

Layout: 8 pages of 64 words, origin 0. Pages 1-5 each hold a 32-entry jump
table (words 0-31, indexed by bits [7:3] of X = n - 3, n = run length in
samples) for one receiver state, followed by that state's code.
"""
import os

HERE = os.path.dirname(os.path.abspath(__file__))

# X = n - 3; bucket b = X >> 3 covers n = 8b+3 .. 8b+10.
#   class 1U  43..57  : buckets 5 (43..50), 6 (51..58: low3 == 7 -> n=58, error)
#   class 2U  91..109 : buckets 11, 12, 13 (107..114: low3 <= 2 ok)
#   class 3U 139..161 : buckets 17, 18, 19 (155..162: low3 == 7 -> error)
#   class 4U 187..213 : buckets 23, 24, 25, 26 (211..218: low3 <= 2 ok)
C1, F1 = [5], 6
C2, F2 = [11, 12], 13
C3, F3 = [17, 18], 19
C4, F4 = [23, 24, 25], 26

IDLE_K = 62          # idle check: the timeout wait starts IDLE_K + 11 clocks into the low run


def measure(p, count):
    """Measure the run that ends at the next edge and jump through page p's
    table. Y holds ~(T_prev + 4), T_prev the clock the previous edge was seen."""
    s = [f"W{p}:",
         "    wait any edge 0",            # T: first clock that sees the edge
         "    mov x, y",                    # T+1
         "    mov x, x + time",             # T+2: X = T - T_prev - 3 = n - 3
         "    mov osr, x",                  # T+3
         "    mov y, ~time",                # T+4: Y = ~(T + 4)
         "    out x, 8",                    # X = high byte of n - 3
         f"    jmp x--, errS{p}",           # n - 3 > 255 (or n < 3): error; else X = 0xFFFF
         ]
    if count:
        s.append("    mput mac.macc, x")     # ACC += (-1) * (-1): count the run
    s.append("    out pc, 5")               # bits [7:3] -> table word
    return s


def type_a(p, name, ok):
    """Bucket whose low3 == 7 is outside the window (upper bound)."""
    return [f"{name}:",
            "    out x, 1", f"    jmp !x, {ok}",
            "    out x, 1", f"    jmp !x, {ok}",
            "    out x, 1", f"    jmp !x, {ok}",
            f"    jmp errS{p}"]


def type_b(p, name, ok):
    """Bucket whose low3 >= 3 is outside the window (upper bound)."""
    return [f"{name}:",
            "    out x, 1", f"    jmp !x, {name}_a", f"    jmp errS{p}",
            f"{name}_a:",
            "    out x, 1", f"    jmp !x, {ok}",
            "    out x, 1", f"    jmp !x, {ok}",
            f"    jmp errS{p}"]


def table(p, mapping):
    """32 jmp words; mapping: bucket -> label; others -> errS{p}."""
    return [f"    jmp {mapping.get(b, f'errS{p}')}" for b in range(32)]


def words(lines):
    n = 0
    for ln in lines:
        t = ln.split(";")[0].strip()
        if not t or t.endswith(":") or t.startswith("."):
            continue
        n += 2 if t.split()[0] == "ljmp" else 1
    return n


def page(p, lines, pad_label=None):
    n = words(lines)
    assert n <= 64, (p, n)
    if pad_label:
        lines = lines + [f"    jmp {pad_label}"] * (64 - n)
    else:
        lines = lines + ["    nop"] * (64 - n)
    return [f"; ---------------- page {p} ----------------"] + lines


def build():
    out = [".program quarun_rx", ".trap trap"]

    # ---- page 0: start, idle, end-of-frame, errors ----
    p0 = [
        "start:",
        "    mov x, ~null",
        "    mput mac.mula, x              ; MAC A = -1: each macc of -1 counts +1",
        "    jmp idle",
        "idle:                             ; outside a frame, line low",
        "trap:                             ; a low run reached 600 samples: the next clock",
        "                                  ; already watches for the next frame's rising edge",
        "    wait 1 pin 0 [3]              ; T: rising edge seen (first run of a frame)",
        "    mov y, ~time                  ; T+4, as in the measure sequence",
        "    ljmp W1",
        "idlechk:                          ; frame closed; Y = ~(T+4), T = the low run's start",
        "    mov isr, y                    ; park the time stamp",
        "    mov x, crc",
        "    jmp !x, crcok",
        "    jmp fbad                      ; check byte wrong",
        "crcok:",
        "    mget x, mac.acc0              ; S = symbols in the body",
        "    mov osr, x",
        "    out y, 14                     ; Y = S >> 2 = bytes",
        "    out x, 2                      ; X = S & 3",
        "    jmp !x, m4ok",
        "    jmp fbad                      ; not whole bytes",
        "m4ok:",
        "    mov x, y",
        "    set y, 18",
        "    skip x<y",
        "    jmp fbad                      ; more than 17 bytes",
        "    set y, 2",
        "    skip x>=y",
        "    jmp fbad                      ; fewer than 2 bytes",
        "    mov osr, ~null                ; trailer 0xFFFF: good frame",
        "    jmp fdone",
        "fbad:",
        "    set x, 1",
        "    mov osr, ~x                   ; trailer 0xFFFE: bad frame",
        "fdone:",
        "    mov x, isr                    ; ~(T+4)",
        "    mov x, x + time               ; X = e - 5, e = clocks since T",
        "    mov isr, osr",
        "    push                          ; the frame's trailer",
        "    mov x, ~x                     ; 4 - e",
        f"    set y, {IDLE_K // 2}",
        "    mov y, y + y",
        "    mov x, x + y                  ; K + 4 - e",
        "idle_pad:",
        f"    jmp x--, idle_pad             ; K + 5 - e ticks: the wait starts at T + {IDLE_K + 12}",
        "    wait 1 pin 0 timeout          ; trap: 600 low samples reached",
        "    set x, 2",
        "    mov isr, ~x",
        "    push                          ; 0xFFFD: idle after the frame < 600: the frame",
        "    jmp errskip                   ; just reported is retracted (error)",
        "err:                              ; any error inside a frame",
        "    set x, 1",
        "    mov isr, ~x",
        "    push                          ; trailer 0xFFFE: bad frame",
        "errskip:                          ; skip to the next low run of >= 600",
        "    wait 0 pin 0 [31]",
        "    nop [31]",
        f"    nop [{IDLE_K + 12 - 65}]",
        "    wait 1 pin 0 timeout",
        "    jmp errskip",
    ]
    out += page(0, p0)

    # ---- page 1: first opening run (high), must be 4U ----
    p1 = table(1, {**{b: "ok1" for b in C4}, F4: "f1"}) + measure(1, False) + [
        "ok1:",
        "    mov crc, null                 ; new frame: CRC-8 (poly 0x2F00 left-justified) = 0",
        "    mov isr, null",
        "    set x, 1",
        "    mput mac.bias, x              ; ACC = 0",
        "    set x, 2",
        "    mput mac.macc, x              ; ACC = -2 (the closing flag's two runs are counted)",
        "    ljmp W2"] + type_b(1, "f1", "ok1") + ["errS1:", "    ljmp err"]
    out += page(1, p1, "errS1")

    # ---- page 2: second opening run (low), must be 4U ----
    p2 = table(2, {**{b: "ok2" for b in C4}, F4: "f2"}) + measure(2, False) + [
        "ok2:", "    ljmp W3"] + type_b(2, "f2", "ok2") + ["errS2:", "    ljmp err"]
    out += page(2, p2, "errS2")

    # ---- page 3: body run ----
    m3 = {**{b: "c1" for b in C1}, F1: "s3f1", **{b: "c2" for b in C2}, F2: "s3f2",
          **{b: "c3" for b in C3}, F3: "s3f3", **{b: "c4" for b in C4}, F4: "s3f4"}
    p3 = table(3, m3) + [
        "c1:                               ; symbol 0",
        "    in null, 1",
        "    in null, 1",
    ] + measure(3, True) + [
        "c2:                               ; symbol 1",
        "    in null, 1",
        "    set x, 1",
        "    in x, 1",
        "    jmp W3",
        "c3:                               ; symbol 2",
        "    set x, 1",
        "    in x, 1",
        "    in null, 1",
        "    jmp W3",
        "c4:                               ; 4U: symbol 3 or closing flag",
        "    ljmp W4",
        "s3f1:", "    ljmp b_f1",
        "s3f2:", "    ljmp b_f2",
        "s3f3:", "    ljmp b_f3",
        "s3f4:", "    ljmp b_f4",
        "errS3:", "    ljmp err",
    ]
    out += page(3, p3, "errS3")

    # ---- page 4: the run after a 4U body run ----
    m4 = {**{b: "sym3" for b in C1}, F1: "s4f1", **{b: "close" for b in C4}, F4: "s4f4"}
    p4 = table(4, m4) + measure(4, True) + [
        "sym3:                             ; 4U + 1U stuff: symbol 3",
        "    set x, 1",
        "    in x, 1",
        "    in x, 1",
        "    mput mac.macc, x              ; ACC -= 1: two runs, one symbol",
        "    ljmp W3",
        "close:                            ; 4U 4U: closing flag",
        "    jmp pin, totail               ; line high now: the second run was low",
        "    ljmp idlechk",
        "totail:",
        "    ljmp W5",
        "s4f1:", "    ljmp a_f1",
        "s4f4:", "    ljmp a_f4",
        "errS4:", "    ljmp err",
    ]
    out += page(4, p4, "errS4")

    # ---- page 5: the 1U tail (high) after a closing flag ending low ----
    p5 = table(5, {**{b: "okT" for b in C1}, F1: "f5"}) + measure(5, False) + [
        "okT:", "    ljmp idlechk"] + type_a(5, "f5", "okT") + ["errS5:", "    ljmp err"]
    out += page(5, p5, "errS5")

    # ---- page 6: body boundary buckets ----
    p6 = (type_a(6, "b_f1", "okc1") + type_b(6, "b_f2", "okc2") + type_a(6, "b_f3", "okc3")
          + type_b(6, "b_f4", "okc4") + [
              "okc1:", "    ljmp c1", "okc2:", "    ljmp c2", "okc3:", "    ljmp c3",
              "okc4:", "    ljmp W4", "errS6:", "    ljmp err"])
    out += page(6, p6, "errS6")

    # ---- page 7: after-4U boundary buckets ----
    p7 = type_a(7, "a_f1", "oks3") + type_b(7, "a_f4", "okcl") + [
        "oks3:", "    ljmp sym3", "okcl:", "    ljmp close", "errS7:", "    ljmp err"]
    out += page(7, p7, "errS7")
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    path = os.path.join(HERE, "quarun_rx.pasm")
    with open(path, "w") as f:
        f.write(build())
    print("wrote", path)
