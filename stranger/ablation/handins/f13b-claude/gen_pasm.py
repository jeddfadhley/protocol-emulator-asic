"""Writes collect.pasm, synd3.pasm, synd2.pasm (development tool; the
hand-in itself only loads the .pasm files). It unrolls the phases and keeps
every block of code inside one 64-word page."""
import os
HERE = os.path.dirname(os.path.abspath(__file__))
W = "wait any edge 6"           # any CLK edge (IN_BASE 2 + 6 = pin 8)


class P:
    def __init__(self, name, head):
        self.out = [f"; {l}" for l in head.strip().splitlines()] + [f".program {name}"]
        self.n = 0

    def emit(self, text):
        for l in text.strip().splitlines():
            l = l.strip()
            if not l:
                continue
            self.out.append(l if l[0] in ";." or l.endswith(":") else "    " + l)
            self.n += self.size(l)

    @staticmethod
    def size(l):
        l = l.split(";")[0].strip()
        return 0 if not l or l.endswith(":") or l.startswith(".") else 2 if l.startswith("ljmp") else 1

    def block(self, text):                    # code that must stay in one page
        s = sum(self.size(l) for l in text.strip().splitlines())
        assert s <= 62, s
        if self.n % 64 + s > 62:              # keep 2 words for the ljmp
            self.newpage()
        self.emit(text)

    def pad_to(self, word):                   # unreachable filler
        while self.n % 64 != word:
            self.emit("nop")

    def newpage(self):
        if self.n % 64:
            l = f"pg{self.n // 64 + 1}"
            self.emit(f"ljmp {l}")
            self.pad_to(0)
            self.emit(f"{l}:")

    def save(self, f):
        with open(os.path.join(HERE, f), "w") as h:
            h.write("\n".join(self.out) + "\n")


SWAP = """; swap X and Y without a spare register
mov x, x + y
mov y, ~y
mov y, y + x
mov y, ~y
mov x, x + y
jmp y--, sw{k}
sw{k}:
mov y, ~y"""


def shift_ladder(p, op):
    """Run `op` 16-N times: jump to word N-1 (on uio2-5) of 15 copies."""
    p.emit(f"page {p.n // 64 + 1}\nmov pc, pins")
    p.pad_to(0)
    p.emit("; 16-N times: entered at word N-1 of the page")
    for _ in range(15):
        p.emit(op)


# ------------------------------------------------------------ syndrome engines
def synd(which):
    A = which == "A"
    F = 3 if A else 2                         # its syndrome flag
    p = P("synd3" if A else "synd2", (
        """WEAVE-8 receiver, engine 1: s3 = n3^n2^n1^p3 for all 2N codewords
(X: codewords 0..N-1, Y: N..2N-1, rings of N bits, first at bit 15), plane n3
(ISR, first at bit 0), pin uio5 = n3 of the current codeword.""" if A else
        """WEAVE-8 receiver, engine 2: s2 = n3^n2^n0^p2 for all 2N codewords
(X: codewords 0..N-1, Y: N..2N-1, rings of N bits, first at bit 15), plane n2
(ISR, first at bit 0), pin uio4 = n2 of the current codeword.""") + f"""
OSR = K = 2^(16-N), the ring's insertion bit; later its count is a counter.
Flags: 1/2/3 syndrome bits s1/s2/s3, 4 last codeword of the half-plane.
Written by gen_pasm.py""")
    k = [0]
    flag = f"clr flag, {F}\nskip !xneg\nset flag, {F}"
    fix = "skip flag 3\njmp {n}\nskip flag 2\njmp {n}\nskip " + ("flag 1" if A else "!flag 1") + "\njmp {n}\n"
    bits = (1, 2, 3, 5) if A else (1, 2, 4, 6)
    p.emit("start:\n; header: 8 edges; X = syndrome, Y = this engine's bit\nset x, 0\nset y, 0")
    for b in range(1, 9):
        p.emit(W)
        if b == (1 if A else 2):
            p.emit("skip !pin\nmov y, ~null")
        if b in bits:
            p.emit("skip !pin\nmov x, ~x")
        if b == bits[-1]:
            p.emit(flag)
        if b == 7:
            p.emit("mov pins, y      [11]  ; raw bit; flag 1 is ready after this\n" + fix.format(n="hok")
                   + "mov pins, ~y\nhok:")
    p.emit("set x, 1")
    shift_ladder(p, "mov x, x + x")
    p.emit("mov osr, x\nset x, 0\nset y, 0")

    def idle(c):
        i = k[0] = k[0] + 1
        p.block(f"; {c}: only count\nid{i}:\n{W} [5]\nskip flag 4\njmp id{i}")

    def xor(c, after=""):
        i = k[0] = k[0] + 1
        p.block(f"""; {c}: ring ^= DAT
rl{i}:
{W}
{flag}
mov x, x + x
jmp pin, rd{i}
skip !flag {F}
mov x, x + osr
jmp rc{i}
rd{i}:
skip flag {F}
mov x, x + osr
rc{i}:
skip flag 4
jmp rl{i}
{after}
""" + SWAP.format(k=i))

    def copy(c):
        i = k[0] = k[0] + 1
        p.block(f"""; {c}: copy n3^n2 from engine 1 (flag 3)
set x, 0
cl{i}:
{W} [4]
mov x, x + x
skip !flag 3
mov x, x + osr
skip flag 4
jmp cl{i}
""" + SWAP.format(k=i))

    keep = "mov isr, ::x            ; keep this half-plane"
    if A:
        xor("n3 a", after=keep)
        for c in ("n3 b", "n2 a", "n2 b", "n1 a", "n1 b"):
            xor(c)
        idle("n0 a"), idle("n0 b"), xor("p3 a"), xor("p3 b"), idle("p2 a")
    else:
        idle("n3 a"), idle("n3 b"), xor("n2 a", after=keep), idle("n2 b")
        copy("n1 a"), copy("n1 b"), xor("n0 a"), xor("n0 b")
        idle("p3 a"), idle("p3 b"), xor("p2 a"), xor("p2 b")
    p.emit("mov osr, null           ; OSR count = 16-N: N more shifts empty it")
    shift_ladder(p, "out null, 1")
    if A:
        idle("p2 b")
    count = "out null, 1\nclr flag, 4\nskip !osre\nset flag, 4"
    for h in "ab":
        cnt = count if (h == "a") == A else ("jmp y--, yd\nyd:\nnop [2]" if A else "nop [3]")
        body = f"""; p1 {h}: each codeword is complete here: correct this engine's bit
f{h}:
{W}
mov pins, isr
{flag}
mov x, x + x
{cnt}
nop [1]
""" + fix.format(n="n" + h) + f"""mov pins, ~isr
n{h}:
in null, 1
skip flag 4
jmp f{h}
"""
        if h == "a":
            body += ("" if A else "wait 1 flag 5\n") + f"""; second half: fetch the plane parked in the MAC, pass the MAC on
mget isr, mac.acc{0 if A else 1}
set x, {2 if A else 0}
mput mac.give, x
set flag, {5 if A else 6}
mov isr, ::isr
mov x, y
set y, 0"""
        elif A:
            body += f"""; p0: pass 2N edges, then the frame is over
mov x, ~y
p0l:
{W}
{W}
jmp x--, p0l
set flag, 5
set flag, 6"""
        else:
            body += "wait 1 flag 5           ; end of the frame"
        p.block(body)
    p.emit("ljmp start")
    p.save("synd3.pasm" if A else "synd2.pasm")
    return p.n


def collect():
    p = P("collect", """WEAVE-8 receiver, engine 0: collects the half-planes, counts the
codewords (flag 4 = last of a half-plane), computes s1, assembles bytes.
Parks: ACC[15:0] = n3 b, ACC[31:16] = n2 b, A = n1 b, X = n1 a, Y = n0 b,
OSR = n0 a. ISR = K = 2^(16-N) while collecting, the output word afterwards.
Pins: uio2-5 = N-1, in the p1 plane the current nibble n0 n1 n2 n3.
RX FIFO: per frame N-1, then ceil(N/2) words of two bytes, first byte on top.
Written by gen_pasm.py""")
    p.emit("set x, 3\nin x, 8\nin null, 8\nmput mac.cfg, isr        ; unsigned operands")
    p.emit("start:\n; header: 8 edges; Y = s1, X = n1, OSR = n0\nset y, 0\nset x, 0\nmov osr, null")
    for b in range(1, 8):
        t = W + "\n"
        if b == 3:
            t += "skip !pin\nmov x, ~null            ; n1\n"
        if b == 4:
            t += "skip !pin\nmov osr, ~null          ; n0\n"
        if b in (1, 3, 4, 7):
            t += "skip !pin\nmov y, ~y               ; s1\n"
        if b == 7:
            t += """mov isr, x
mov x, y
clr flag, 1
skip !xneg
set flag, 1
mov x, isr
mov pins, osr
set pins, 0
skip !xneg
set pins, 1
skip flag 1
jmp hok
skip !flag 3
jmp hs3
skip !flag 2
mov pins, ~osr          ; 011: flip n0
jmp hok
hs3:
skip !flag 2
jmp hok
skip !xneg              ; 101: flip n1
set pins, 0
skip xneg
set pins, 1
hok:"""
        p.block(t)
    p.block(W + "\nmov isr, null\nin pins, 4\npush                    ; N-1 to the host\nset x, 1\n"
            "nop\nnop")
    shift_ladder(p, "mov x, x + x")
    p.emit("mov isr, x              ; K, also the count marker each X starts from")
    post = {
        "n3 b": "set y, 1\nmput mac.mula, y\nmput mac.mul, x         ; ACC = n3 b",
        "n2 b": "set y, 1\nmov y, ::y\nmput mac.mula, y\nmput mac.macc, x\n"
                "mput mac.macc, x        ; ACC += n2 b << 16",
        "n1 a": "mov y, x",
        "n1 b": "mput mac.mula, x        ; A = n1 b\nset x, 1\nmput mac.give, x        ; engine 1 reads it next",
        "n0 a": "mov osr, ::x",
        "n0 b": "mov isr, x\nmov x, y                ; X = n1 a\nmov y, isr [8]          ; Y = n0 b\n"
                "clr flag, 4\nmov isr, null",
    }
    for i, c in enumerate("n3 a,n3 b,n2 a,n2 b,n1 a,n1 b,n0 a,n0 b".split(",")):
        p.block(f"""; {c}
mov x, isr
c{i}:
{W}
clr flag, 4
skip !xneg
set flag, 4
mov x, x + x
skip !pin
mov x, x + isr
skip flag 4
jmp c{i}
""" + post.get(c, ""))
    if p.n % 64 > 45:
        p.newpage()
    p.emit("; p3 a, p3 b, p2 a, p2 b: pass N edges each: enter at word 64-N of the page\n"
           f"cnt:\npage {p.n // 64}\nmov pc, ~pins")
    p.pad_to(48)
    for _ in range(16):
        p.emit(W)
    p.emit("""set flag, 4 [24]
clr flag, 4
; four passes, counted in flags 0 and 7
skip flag 0
jmp ca
clr flag, 0
skip flag 7
jmp cb
clr flag, 7
ljmp final
ca:
set flag, 0
ljmp cnt
cb:
set flag, 7
ljmp cnt
tail:
clr flag, 7
mov x, y
skip !xodd
push                    ; N odd: one byte is left
wait 1 flag 6           ; end of the frame
ljmp start""")
    pg = p.n // 64 + 1
    p.pad_to(0)
    p.emit("; n3^n1^n0 of the raw nibble on uio2-5 (word 0-15)")
    for v in range(16):
        p.emit("jmp " + ("odd" if (v >> 3 ^ v >> 1 ^ v) & 1 else "even"))
    p.emit(f"""; p1: each codeword is complete here
.wrap_target
final:
{W}
mov pins, osr           ; n0
set pins, 0
skip !xneg
set pins, 1             ; n1
clr flag, 1
page {pg} [1]             ; the pins settle
mov pc, pins
even:
jmp pin, s1one
jmp s1zero
odd:
jmp pin, s1zero
s1one:
set flag, 1
skip !flag 3
jmp s3one
skip !flag 2
mov pins, ~osr [2]      ; 011: flip n0
jmp nib [4]
s3one:
skip !flag 2
jmp w5
skip !xneg              ; 101: flip n1
set pins, 0
skip xneg
set pins, 1 [2]
jmp nib
w5:
jmp nib [6]
s1zero:
nop [10]
nib:
in pins, 4              ; the corrected nibble
push iffull
mov x, x + x
out null, 1
skip !flag 7
jmp y--, yd
yd:
skip flag 4
jmp final
skip !flag 7
jmp fin
mov osr, ::y            ; second half: n0 b, n1 b
set y, 0
set x, 1
wait 1 flag 6
mput mac.mul, x         ; ACC = A
set flag, 7
mget x, mac.acc0
.wrap
fin:
ljmp tail""")
    p.save("collect.pasm")
    return p.n


if __name__ == "__main__":
    print("words:", collect(), synd("A"), synd("B"))
