"""Rebuild the .pasm sources with python3 stranger/f07b/build.py.

Only a development aid. Expand repeated states and pad pages explicitly.
"""
from pathlib import Path

HERE = Path(__file__).resolve().parent


class Source:
    def __init__(self):
        self.lines = []
        self.pc = 0

    def add(self, source):
        for line in source.strip('\n').splitlines():
            line = line.strip()
            op = line.split(';')[0].strip()
            if op and not op.startswith('.') and not op.endswith(':'):
                self.pc += 2 if op.startswith('ljmp ') else 1
                line = '    ' + line
            self.lines.append(line)

    def page(self, n):
        assert self.pc <= n*64, (self.pc, n)
        if self.pc < n*64:
            self.add('; Page alignment')
            while self.pc < n*64:
                self.add('nop')
        self.add(f'\n; Page {n}')

    def save(self, name):
        assert self.pc <= 512
        print(name, self.pc)
        (HERE / (name + '.pasm')).write_text('\n'.join(self.lines) + '\n')


def edges():
    p = Source()
    p.add("""
    .program edges
    ; Engine 2. State suffix = last AB. JMP_PIN = A, IN_BASE = B.
    ; X holds complemented TIME at edge+17. Compare at edge+1, so X = d-17.
    pull
    mov isr, osr    ; 151-17
    pull            ; 500-17
    """)
    for i in range(4):
        if i == 2:
            p.page(1)
        a, b = divmod(i, 2)
        s = f"{a}{b}"
        p.add(f"""
        ab{s}:
        wake {'!' if a else ''}pin
        wait {1-b} pin 0
        mov x, x + time
        skip !flag 3
        jmp bypass{s}        ; long idle or already bad
        set y, 13
        skip x>=y
        set flag, 3          ; too close
        mov y, isr
        skip x<y
        jmp gap{s}
        jmp sample{s} [2]
        gap{s}:
        mov y, osr
        skip x>=y
        set flag, 2          ; short inter-frame silence
        sample{s}:
        mov x, pins
        jmp pin, {'b' if a else 'a'}{s}
        """)
        for wire in (1-a, a):
            new = f'{a ^ (wire==0)}{b ^ (wire==1)}'
            p.add(f"""
            {'ab'[wire]}{s}:
            skip {'!' if b==wire else ''}xodd
            set flag, 3          ; B not at expected level
            mov x, ~time
            set flag, {wire}
            ljmp ab{new}
            """)
        p.add(f'bypass{s}:\njmp sample{s} [8]')
    p.save('edges')


def check():
    p = Source()
    p.add("""
    .program check
    ; Engine 1. ISR holds the remainder left justified between digits.
    ; Shift in the implicit four zero bits at the start of T.
    init:
    set x, 4
    mov isr, x
    set x, 11
    in x, 4
    in null, 8          ; FF advanced by four zeros = 4B
    ready:
    wake flag 7
    wait 1 flag 6
    skip !flag 7
    jmp finish
    mov osr, isr
    page 1
    out pc, 2           ; top two remainder bits

    finish:
    mov x, isr
    clr flag, 4
    jmp !x, good
    jmp ack
    good:
    set flag, 4
    ack:
    clr flag, 7
    jmp init

    ; Six old bits remain in OSR. Copy runs, complementing only
    ; those under set mask bits, then append the two low bits.
    """)
    for feedback, mask in enumerate([0, 0x1d, 0x3a, 0x27]):
        p.add(f'fb{feedback}:  ; XOR {mask:02X}')
        bits = f'{mask:08b}'[:6]
        first = True
        while bits:
            value = bits[0]
            n = len(bits) - len(bits.lstrip(value))
            bits = bits[n:]
            if first:
                assert value == '0'
                p.add(f'out isr, {n}')
                first = False
            else:
                p.add(f'out x, {n}')
                if value == '1':
                    p.add('mov x, ~x')
                p.add(f'in x, {n}')
        if mask:
            p.add(f'set x, {mask&3}\nin x, 2\nin null, 8')
        else:
            p.add('in null, 10')
        p.add('jmp ready')
    p.page(1)
    for high in range(4):
        p.add(f'jmp high{high}')
    for high in range(4):
        p.add(f"""
        high{high}:
        skip !flag 4
        jmp upper{high}
        skip !flag 5
        jmp low{high}
        ljmp fb{high}
        low{high}:
        ljmp fb{high^1}
        upper{high}:
        skip !flag 5
        jmp both{high}
        ljmp fb{high^2}
        both{high}:
        ljmp fb{high^3}
        """)
    p.save('check')


def frame():
    p = Source()
    p.add("""
    .program frame
    ; Engine 0. Start before the first A burst. X counts nibbles
    ; remaining, OSR counts byte bits, ISR assembles two bytes.
    ljmp idle
    """)
    for d in range(4):
        if d:
            p.page(d)
        for wire in range(2):
            name = 'ab'[wire] + str(d+1)
            p.add(f"""
            ; {name.upper()}: {d+1} edge(s) so far. The watchdog gives
            ; the next edge at least 160 clocks to arrive.
            {name}:
            set y, 31
            poll_{name}:
            skip !flag {wire}
            jmp more_{name}
            skip !flag {1-wire}
            jmp digit_{name}
            jmp y--, poll_{name}
            ljmp abort
            more_{name}:
            clr flag, {wire}
            ljmp {'ab'[wire]+str(d+2) if wire==0 or d<3 else 'drain'}
            digit_{name}:
            clr flag, {1-wire}
            set y, {d}
            in y, 2
            {'set' if d&2 else 'clr'} flag, 4
            {'set' if d&1 else 'clr'} flag, 5
            set flag, 6
            out null, 2
            ljmp {'b1' if wire==0 else 'nibble'}
            """)
        if not d:
            p.add("""
            nibble:
            jmp x--, length_ok
            ljmp drain       ; 32nd nibble
            length_ok:
            jmp !osre, a1
            ljmp pair
            """)
    p.page(4)
    p.add("""
    ; The first end burst must be A. Check that it ends low.
    a5:
    set y, 31
    poll_a5:
    skip !flag 0
    jmp a6
    skip !flag 1
    jmp last_b
    jmp y--, poll_a5
    ljmp abort
    a6:
    clr flag, 0
    set y, 31
    poll_a6:
    skip !flag 0
    jmp extra_a
    skip !flag 1
    jmp last_b
    jmp y--, poll_a6
    ljmp abort
    extra_a:
    ljmp drain

    last_b:
    clr flag, 1
    mov osr, x
    mov x, pins
    skip !xodd
    jmp extra_a
    ; Save 6 minus the count in X. At five and six sample the
    ; actual B level before waiting for silence or another edge.
    set x, 5
    b_end:
    set y, 1
    skip x<y
    jmp one_or_more
    jmp pin, last_high
    jmp last_low
    one_or_more:
    jmp x!=y, last_high
    jmp pin, last_high
    last_low:
    ; A 151..499 gap may have arrived just before the watchdog
    ; expired. Never join these fragments into a valid frame.
    skip !flag 2
    jmp extra_a
    set y, 31
    poll_low:
    skip !flag 0
    jmp more_low
    skip !flag 1
    jmp more_low
    jmp y--, poll_low
    ljmp finish
    more_low:
    skip !flag 2
    jmp split
    jmp extra_b
    split:
    ljmp finish
    last_high:
    set y, 31
    poll_high:
    skip !flag 0
    jmp extra_a
    skip !flag 1
    jmp extra_b
    jmp y--, poll_high
    ljmp abort
    extra_b:
    skip !flag 0
    jmp extra_a
    clr flag, 1
    jmp x--, b_end
    jmp extra_a
    """)
    p.page(5)
    p.add("""
    ; Each byte triggers this path. X bit 1 distinguishes high
    ; and low bytes. Quote FF early to avoid a double FIFO push
    ; just before a possible run of zero bytes.
    pair:
    mov osr, x
    out null, 1
    out y, 1
    jmp !y, low_byte
    mov osr, ~isr
    out y, 8
    jmp !y, escape
    next_byte:
    mov osr, null
    ljmp a1
    escape:
    set y, 1
    mov isr, ~y     ; FFFE: next pair has high byte FF
    push
    mov isr, y      ; use 01 as placeholder, away from markers
    jmp next_byte
    low_byte:
    mov y, isr
    jmp !y, zeros
    emit:
    push
    jmp next_byte
    zeros:
    mov isr, ~null  ; FFFF carries two zero bytes
    jmp emit

    ; X saved in OSR at start of last B burst. An odd number
    ; of nibbles, at least three, leaves X even and below 30.
    finish:
    set flag, 7
    wait 0 flag 7
    skip flag 4
    jmp invalid
    skip !flag 3
    jmp invalid
    mov x, osr
    set y, 30
    skip x<y
    jmp invalid
    skip !xodd
    jmp invalid
    out null, 1
    out x, 1         ; bit 1 of remaining nibbles
    jmp !x, complete
    set y, 3         ; FFFC: C alone still in ISR. Discard C.
    jmp report
    complete:
    set y, 2         ; FFFD: last pair includes C
    jmp report
    invalid:
    set y, 4         ; FFFB: discard the incomplete record
    report:
    mov isr, ~y
    push
    clr flag, 3
    ljmp quiet
    """)
    p.page(6)
    p.add("""
    ; Discard until a full quiet window. Don't let a malformed
    ; burst start a fresh record in the middle of a frame.
    drain:
    clr flag, 0
    clr flag, 1
    clr flag, 2
    set y, 31
    flush:
    skip !flag 0
    jmp drain
    skip !flag 1
    jmp drain
    jmp y--, flush
    abort:
    set flag, 7
    wait 0 flag 7
    ljmp invalid

    ; After another 384 clocks, ignore the next TIME difference.
    ; This includes initial idle and avoids ambiguity after wraps.
    quiet:
    set y, 31
    delay1:
    skip !flag 0
    jmp first
    skip !flag 1
    jmp wrong
    jmp y--, delay1 [1]
    set y, 31
    delay2:
    skip !flag 0
    jmp first
    skip !flag 1
    jmp wrong
    jmp y--, delay2 [1]
    idle:
    set flag, 3
    wait_first:
    skip !flag 0
    jmp first
    skip !flag 1
    jmp wrong
    jmp wait_first
    first:
    clr flag, 3
    clr flag, 0
    skip !flag 2
    jmp wrong
    set x, 31
    mov osr, null
    out null, 4      ; implicit top nibble of T
    mov isr, null
    ljmp a1
    wrong:
    jmp drain
    """)
    p.save('frame')


if __name__ == '__main__':
    edges()
    check()
    frame()
