"""Make a sample-indexed test capture for run_receive.py."""
from pathlib import Path
import random, json, sys

def word(n):
    a,b,c,d = [n >> i & 1 for i in (3,2,1,0)]
    return [a,b,c,d,a^b^c,a^b^d,a^c^d,b^c^d]

def frame(msg, flip):
    ws = [word(len(msg)-1)] + [word(n) for v in msg for n in (v>>4,v&15)]
    for i,w in enumerate(ws):
        for j in flip(i):
            w[j] ^= 1
    return ws[0] + [v for plane in zip(*ws[1:]) for v in plane]

def generate(lengths, mode, errors, seed):
    rng = random.Random(seed)
    t = 50
    changes = {0:0}
    items = []
    rate = {'fast':0.97,'slow':1.03}.get(mode, rng.uniform(.97,1.03))
    for k,n in enumerate(lengths):
        msg = [rng.randrange(256) for _ in range(n)]
        if errors == 'sweep':
            assert n == 16
            msg = [17*i for i in range(16)]
        if mode == 'example':
            msg = [92]
        items.append({'msg':msg,'bits':8*n})
        def flip(i):
            if errors == 'sweep':
                return [] if k == 8 else [k]
            if errors == 'header' and i == 0:
                return [0,6]
            if errors == 'single':
                return [(i+k+seed)%8]
            if errors == 'random':
                return [rng.randrange(8)] if rng.randrange(2) else []
            if errors == 'double' and i == n:
                return [1,5]
            return []
        bits = frame(msg,flip)
        if mode == 'example':
            assert ''.join(map(str,bits)) == '000000000111001010001101'
        if k:
            t += {'min':150, 'hold':150, 'badgap':149}.get(mode,rng.randint(300,800))
        last = 0
        base = t
        for i,bit in enumerate(bits):
            if mode == 'hold':
                u = t+11 if i else t-11
                if i:
                    t += 38
            elif mode in ('fast','slow','random'):
                t = round(base+50*i*rate) + rng.randint(-2,2)
                u = round(base+(50*i-25)*rate)+rng.randint(-2,2)
            else:
                if i:
                    t += {'min':38,'max':62,'wide':rng.randint(38,62)}.get(mode,int(mode) if mode.isdigit() else 50)
                u = t-11 if mode in ('min','max','wide') else t-25
            if bit != last:
                changes[u] = ((i&1) | bit<<1)<<16
            changes[t] = ((1-i%2) | bit<<1)<<16
            last = bit
        if last:
            changes[t+(11 if mode in ('min','max','wide') else 25)] = 0
    changes[t+150]=0
    return changes,items

if __name__ == '__main__':
    lengths,mode,errors,seed = sys.argv[1:]
    ns = list(range(1,17)) if lengths=='all' else list(map(int,lengths.split(',')))
    changes, items = generate(ns,mode,errors,int(seed))
    here = Path(__file__).parent
    (here/'signal.txt').write_text(''.join(f'{t} {v:x}\n' for t,v in sorted(changes.items())))
    (here/'msgs.json').write_text(json.dumps(items))
