"""Directed tests for f06a: build captures from explicit runs."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import send, dec2


def build(bursts_, high=50, low_in=50, low_b=200, dat_off=100, lead=500, tail=700, gaps=None):
    """bursts_: list of messages, each list of (n,d). returns samples."""
    out = [0] * lead
    dat = 0
    for mi, bl in enumerate(bursts_):
        for bi, (n, d) in enumerate(bl):
            # we are in a CLK low run; set DAT dat_off before next rise
            if bi > 0:
                # pending low run before this burst is low_b; DAT change at low_b-dat_off
                out += [dat << 1] * (low_b - dat_off)
                dat = d
                out += [dat << 1] * dat_off
            else:
                # message gap already emitted with dat old; change dat_off before rise
                k = min(dat_off, len(out))
                for i in range(len(out) - k, len(out)):
                    out[i] = d << 1
                dat = d
            for p in range(n):
                if p:
                    out += [dat << 1] * low_in
                out += [1 | (dat << 1)] * high
        if mi < len(bursts_) - 1:
            out += [dat << 1] * (gaps[mi] if gaps else 1000)
    out += [dat << 1] * tail
    return out


B = send.bursts([12, 200])


def run(name, cap, expect_valid, expect_msgs=None):
    m, p = dec2.decode(cap)
    ok = (not p) == expect_valid and (expect_msgs is None or m == expect_msgs)
    print('ok  ' if ok else 'FAIL', name, m, p[:3])


run('nominal', build([B]), True, [[12, 200]])
run('high 40', build([B], high=40), True, [[12, 200]])
run('high 60', build([B], high=60), True, [[12, 200]])
run('high 39', build([B], high=39), False)
run('high 61', build([B], high=61), False)
run('low_in 60', build([B], low_in=60), True)
run('low_in 61', build([B], low_in=61), False)
run('low_b 160', build([B], low_b=160, dat_off=80), True)
run('low_b 159', build([B], low_b=159, dat_off=80), False)
run('low_b 240', build([B], low_b=240), True)
run('low_b 241', build([B], low_b=241), False)
run('gap 600', build([B, B], gaps=[600]), True, [[12, 200], [12, 200]])
run('gap 599', build([B, B], gaps=[599]), False)
run('dat 20 before rise', build([B], dat_off=20), True)
run('dat 19 before rise', build([B], dat_off=19), False)
run('dat 20 after fall', build([B], dat_off=180), True)
run('dat 19 after fall', build([B], dat_off=181), False)
run('dat lead 0', build([B], lead=100, dat_off=100), False)  # DAT high at sample 0
bad_chk = B[:-2] + [(2, 0)] + B[-1:]  # change last symbol
run('bad check', build([bad_chk]), False)
run('one burst', build([[(5, 1)]]), False)
run('only markers', build([[(5, 1), (5, 0)]]), False)
run('no end marker', build([B[:-1]]), False)
run('5 in middle', build([B[:3] + [(5, 0)] + B[3:]]), False)
run('wrong start d', build([[(5, 0)] + B[1:]]), False)
# padding: message of 1 byte -> K=2, 16 bits, S=6, 2 pad bits
B1 = send.bursts([7])
run('1 byte', build([B1]), True, [[7]])
B1p = B1[:-2] + [(B1[-2][0], 1 - B1[-2][1])] + B1[-1:]
run('1 byte bad pad', build([B1p]), False)
run('15 bytes', build([send.bursts(list(range(15)))]), True, [list(range(15))])
run('16 bytes', build([send.bursts(list(range(16)))]), False)
# DAT edge inside burst
cap = build([B])
i = 500 + 50 + 20
cap = cap[:i] + [v & 1 for v in cap[i:i + 10]] + cap[i + 10:]
run('dat glitch inside burst low', cap, False)
run('empty', [], True, [])
