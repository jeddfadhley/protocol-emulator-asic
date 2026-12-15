"""Examiner's scratch check: every annotation class, not only ANNOTATION."""
import collections
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'sw'))
sys.path.insert(0, HERE)
import hidden as H                      # noqa: E402
from pemu import sigrok                 # noqa: E402

for seed in ['a', 'b', 'c']:
    msgs = H.messages(random.Random(seed))
    for c in [None] + H.CORNERS:
        sig = H.stimulus(msgs, random.Random(seed + 't'), c)
        res = sigrok.decode(H.DECODER, sig + [sig[-1]] * 10000, H.CHANNELS, H.SAMPLERATE)
        cnt = collections.Counter(d[0] for ss, es, n, k, d in res if k == 'ann')
        hdr = [d[1][0] for ss, es, n, k, d in res
               if k == 'ann' and d[0] in ('size', 'source', 'dest', 'command', 'checksum')]
        want = []
        for m in msgs:
            fb = H.frame_bytes(m)
            want += ['Size: %02X' % fb[0], 'SrcAP: %02X' % fb[1], 'DstAP: %02X' % fb[2],
                     'Cmd: %02X' % fb[3], 'Cksum: %02X' % fb[-1]]
        print(seed, c, len(sig), dict(cnt), 'headers+cksum ok' if hdr == want else 'HDR BAD',
              'data ok' if sigrok.texts(res, 'data') == H.expected(msgs) else 'DATA BAD',
              [len(m['data']) for m in msgs])
