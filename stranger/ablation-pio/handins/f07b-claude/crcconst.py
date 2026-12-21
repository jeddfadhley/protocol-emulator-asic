"""Design aid, not used by handin.py: find the constants K, m of crc.pasm's
reset, so that rev5(K)<<3, stepped m+1 times with zero data, is the CRC state
(augmented form: data enters at bit 0) that stands for init 0xFF, just before
the first digit of T."""


def step(c, d=0):
    f = c >> 7
    c = (c << 1 | d) & 0xFF
    return c ^ (0x1D if f else 0)


def direct(bs):
    c = 0xFF
    for b in bs:
        c ^= b
        for _ in range(8):
            c = (c << 1 ^ 0x1D if c & 0x80 else c << 1) & 0xFF
    return c


def aug(s, bs):
    for b in bs:
        s = step(s, b)
    return s


def bits(v, n):
    return [v >> i & 1 for i in range(n - 1, -1, -1)]


if __name__ == "__main__":
    assert direct([9]) == 0x31 and direct([0x31, 0x32, 0x33]) == 0x9D
    S = [s for s in range(256)
         if all(aug(s, bits(t, 4) + bits(direct([t]), 8)) == 0 for t in range(16))]
    print("state before T:", [hex(s) for s in S])
    for m in range(32):
        for k in range(32):
            c = int(f"{k:05b}"[::-1], 2) << 3
            for _ in range(m + 1):
                c = step(c)
            if c == S[0]:
                print("m", m, "K", k)
