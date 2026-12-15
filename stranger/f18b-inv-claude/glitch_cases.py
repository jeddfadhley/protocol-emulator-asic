import sys
sys.path.insert(0, 'stranger/f18b')
import tests, gen
E, W = gen.E, gen.W
m, good = [5, 300], [0o1234]
base = tests.msg_runs(m)
for k in (4, 6, 8):
    v = base[k][0]
    for at, ln, lab in ((10, 5, E | W), (5, 3, 0), (20, 3, 0), (26, 3, 0), (2, 2, E | W)):
        rest = 40 - at - ln
        runs = base[:k] + [(v, at), (lab, ln), (v, rest)] + base[k + 1:]
        ok, got, rep = tests.run(tests.capture([runs, tests.msg_runs(good)]), [good])
        print(k, 'pulse', at, ln, hex(lab), 'rejected' if ok else f'MISSED {got}')
    # glitch in a space
    vq = base[k + 1][0]
    for at, ln in ((5, 3), (20, 3), (27, 3)):
        runs = base[:k + 1] + [(0, at), (E, ln), (0, 40 - at - ln)] + base[k + 2:]
        ok, got, rep = tests.run(tests.capture([runs, tests.msg_runs(good)]), [good])
        print(k + 1, 'space', at, ln, 'rejected' if ok else f'MISSED {got}')
