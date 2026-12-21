"""Generate malformed frames interleaved with independent good messages."""
import json
from sender import HERE, bursts

signal = ['0 0']
expected = []
t = 0
levels = 0


def send(counts, gap=500, swap=0, short=None):
    global t, levels
    index = 0
    for i, count in enumerate(counts):
        for _ in range(count):
            if index == 3 and short == 0:
                signal.pop()  # merge this edge and the previous one
            else:
                t += gap if not index else short if index == 3 and short is not None else 50
            levels ^= 1 << (i%2 ^ swap)
            signal.append(f'{t} {levels<<16:x}')
            index += 1
    assert levels == 0


def good():
    tag = len(expected) % 16
    data = [1, tag, 255, 0]
    send(bursts(tag, data))
    expected.append(dict(msg=dict(tag=tag, data=data), bits=36))


good()
sample = bursts(9, [])
send(bursts(8, [255, 255, 0], flip=1))
good()
send(sample, swap=1)
good()
send(sample, short=29)
good()
send(sample, short=0)
good()
send(sample, short=151)  # gap in the middle of otherwise valid digits
good()
send(sample, gap=151)
good()
send(sample, gap=499)
good()
send([2, 2, 4, 4])
good()
send([2, 2, 6, 6])
good()
send([2, 2, 2, 2, 6, 6])
good()
send(bursts(4, [0]*15))
good()
send(sample[:-1] + [4])
good()
send(sample[:-2] + [7, 6])
good()
send(sample + [2])
good()
send(sample[:-1])
good()
(HERE/'bad.txt').write_text('\n'.join(signal+[f'{t+1} 0'])+'\n')
(HERE/'good.json').write_text(json.dumps(expected)+'\n')
