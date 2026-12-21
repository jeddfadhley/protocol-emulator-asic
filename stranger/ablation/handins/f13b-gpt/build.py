"""Generate the three static assembly files. Run offline, not part of setup."""
from pathlib import Path

class Code:
    def __init__(self, name):
        self.name = name
        self.lines = ['.program ' + name]
        self.pc = 0

    def __call__(self, s):
        for line in s.strip().splitlines():
            t = line.strip()
            if not t:
                continue
            if t.startswith(';') or t.endswith(':'):
                self.lines.append(t)
            else:
                self.lines.append('    ' + t)
                self.pc += 2 if t.startswith('ljmp ') else 1

    def at(self, p, k=0):
        self.lines.append('')
        assert self.pc <= p*64+k, (self.name, self.pc, p*64+k)
        while self.pc < p*64+k:
            self('nop')
        self('; Page %d, offset %d' % (p, k))

    def save(self):
        print(self.name, self.pc)
        Path(__file__).with_name(self.name+'.pasm').write_text('\n'.join(self.lines)+'\n')

def decode7(v):
    # Find unique radius-one ball of the punctured code.
    for n in range(16):
        parity = [bin(n & mask).count('1') % 2 for mask in (14,13,11,7)]
        c = 8*n + 4*parity[0] + 2*parity[1] + parity[2]
        d = bin(c ^ v).count('1')
        if d <= 1:
            return n, ('any' if not d else str(parity[3]))
    assert False

def decoder():
    c = Code('decode')
    c('''
    ; Engine 0. CLK is pin 8, jmp pin is DAT. Start the MAC on engine 2.
    start:
    clr flag, 3
    clr flag, 1
    clr flag, 5
    clr flag, 6
    clr flag, 7
    set y, 0
    mov isr, null
    set x, 1
    ; Header high pair to OSR, next four bits to ISR.
    ''')
    for i in range(6):
        c('''wait any edge 0
        skip pin
        in null, 1
        skip !pin
        in x, 1''')
        if i == 1:
            c('in null, 13\nmov x, isr\nmov x, x + x\nmov osr, x\nset x, 1\nmov isr, null')
        if i == 0:
            c('set flag, 1')
    c('''wait any edge 0
    set x, 1
    skip !pin
    set x, 17
    mov x, x + isr
    mov isr, null
    ljmp dispatch
    fault:
    set flag, 1
    jmp fault''')

    c.at(1)
    for i in range(4):
        c(f'jmp tab{i}')
    c.at(1,8)
    c('''mget osr, mac.acc1
    set x, 3
    mput mac.log, x
    jmp bit''')
    c.at(1,12)
    c('''mget osr, mac.acc0
    set x, 4
    mput mac.log, x
    jmp bit''')
    c.at(1,16)
    c('''set x, 1
    mput mac.mul, x
    mget osr, mac.acc0
    ; One pass per bit on plane 7. X = 1 + (p1 n1 n0 p3 p2).
    bit:
    wait any edge 0
    jmp !y, last
    sample:
    set x, 1
    skip !pin
    set x, 2''')
    for f in range(4):
        c(f'''mov x, x + x
        skip flag {f}
        jmp x--, next{f}
        next{f}:''')
    c('''dispatch:
    out pc, 2''')
    for i in range(4):
        c(f'tab{i}:\npage {4+i}\nmov pc, x')
    c('''result:
    in x, 4
    jmp y--, more
    skip !flag 4
    jmp final
    ljmp header
    final:
    ljmp finish
    more:
    jmp !osre, bit
    mget x, mac.lgq
    mov pc, x
    last:
    set flag, 4
    jmp sample''')
    c.at(2)
    c('''header:
    mov y, isr
    push
    wait 0 gpio 8
    skip !flag 5
    jmp pin, err
    skip !flag 6
    jmp test_one
    jmp good
    test_one:
    jmp pin, good
    err:
    ljmp fault
    good:
    clr flag, 1
    clr flag, 5
    clr flag, 6
    set x, 8
    skip x>=y
    set flag, 7
    skip x!=y
    set flag, 7
    set flag, 2
    ; Plane 1. Signal final pair at the rise, hold through the fall.
    mov x, y
    first:
    wait 1 gpio 8
    jmp !x, first_end
    wait 0 gpio 8
    jmp x--, first
    first_end:
    set flag, 4
    wait 0 gpio 8 [14]
    clr flag, 4
    set flag, 3
    set x, 2
    mov isr, x
    mov x, y
    ; Plane 2. Fetch the first group when engine 2 offers it.
    second:
    wait 1 gpio 8
    skip !flag 1
    jmp fetch
    continue2:
    jmp !x, second_end
    wait 0 gpio 8
    jmp x--, second
    fetch:
    mget osr, mac.acc0
    mput mac.give, isr
    clr flag, 1
    jmp continue2
    second_end:
    set flag, 4
    wait 0 gpio 8 [15]
    clr flag, 4
    set flag, 5
    mov x, y
    third:
    wait 1 gpio 8
    skip !flag 1
    jmp fetch3
    continue3:
    jmp !x, third_end
    wait 0 gpio 8
    jmp x--, third
    fetch3:
    mget osr, mac.acc0
    mput mac.give, isr
    clr flag, 1
    jmp continue3
    third_end:
    set flag, 4
    wait 0 gpio 8 [14]
    clr flag, 4''')
    c.at(3)
    c('''mov x, y
    plane4:
    wait 1 gpio 8
    jmp !x, end4
    wait 0 gpio 8
    jmp x--, plane4
    end4:
    set flag, 4
    wait 0 gpio 8 [12]
    clr flag, 4
    set flag, 6''')
    for p in (5,6):
        c(f'''mov x, y
        ; Send a marker 26 clocks after each edge to engine 1.
        plane{p}:
        wait 1 gpio 8
        jmp !x, end{p}
        nop [23]
        set flag, 3
        wait 0 gpio 8 [25]
        set flag, 3
        jmp x--, plane{p}
        end{p}:
        set flag, 4 [23]
        set flag, 3
        wait 0 gpio 8 [12]
        clr flag, 4''')
        if p==5:
            c('nop [11]\nset flag, 3')
    c('''mov y, y + y
    set x, 1
    mov y, y + x
    set x, 2
    mput mac.log, x
    mov isr, null
    set flag, 5
    set flag, 6 [4]
    set flag, 3
    ljmp bit
    finish:
    ; Send remaining byte (or zero for even N). Wait for both masks.
    clr flag, 0
    clr flag, 2
    push
    wait 1 flag 0
    wait 1 flag 2
    set x, 2
    mput mac.give, x
    ljmp start''')
    for pair in range(4):
        c.at(4+pair)
        c('''; Address 1..32. The two high data bits select the page.
        nop''')
        # Singleton paths can reuse the address itself (or X-1)
        # wherever its low four bits are already the answer.
        outs = {'0':set(), '1':set(), 'any':set()}
        for a in range(32):
            n, check = decode7((pair<<5) | ((a & 15)<<1) | (a>>4))
            diff = (a+1-n) % 16
            if diff <= 1:
                dec = 'x--, ' if diff else ''
                c(f'jmp {dec}t{pair}v{check}')
            else:
                outs[check].add(n)
                c(f'jmp t{pair}n{n}_{check}')
        for check in ('0','1','any'):
            ns = sorted(outs[check])
            for n in ns:
                c(f't{pair}n{n}_{check}:\nset x, {n}')
                if n != ns[-1]:
                    c(f'jmp t{pair}v{check}')
            c(f't{pair}v{check}:')
            if check!='any':
                c(f'set flag, {5+int(check)}')
            c('ljmp result')
    c.save()

def helper(b):
    c = Code('parity' if b else 'data')
    f = 2 if b else 0
    v = 6 if b else 5
    if b:
        c('''; Engine 2. Zip n3 (from engine 1) and n2 (wire) into groups
        ; of eight. Transfer the first group through the shared accumulator.
        init:
        mov x, ~null
        mput mac.cfg, x
        ljmp monitor
        pack:
        wait 1 flag 3
        mov osr, ~null
        clr flag, 2
        set y, 0
        block:
        set x, 3
        pair:
        wait 1 gpio 8 [3]
        skip flag 0
        in null, 1
        skip !flag 0
        in osr, 1
        in pins, 1
        wait 0 gpio 8 [3]
        skip flag 0
        in null, 1
        skip !flag 0
        in osr, 1
        in pins, 1
        skip !flag 4
        jmp partial
        jmp x--, pair
        jmp full
        partial:
        set flag, 2
        pad_group:
        jmp !x, full
        in null, 4
        jmp x--, pad_group
        full:
        mov x, y
        jmp !x, give_first
        jmp x--, sub
        sub:
        jmp !x, high
        jmp x--, sub2
        sub2:
        jmp !x, low
        mput mac.mula, isr
        ljmp packed
        high:
        set x, 1
        mov x, ::x
        mput mac.mula, x
        mput mac.mul, isr
        mput mac.macc, isr
        set y, 2
        jmp next_block
        low:
        set x, 1
        mput mac.mula, x
        mput mac.macc, isr
        set y, 3
        jmp next_block
        give_first:
        set x, 1
        mput mac.mula, x
        mput mac.mul, isr
        set y, 1
        set x, 0
        mput mac.give, x
        set flag, 1
        next_block:
        skip flag 2
        jmp block
        ljmp packed''')
    else:
        c('''; Engine 1. Capture the first plane for retransmission on flag 0.
        init:
        wait 1 flag 2
        set y, 7
        n3:
        wait 1 gpio 8
        in pins, 1
        wait 0 gpio 8
        in pins, 1
        skip !flag 4
        jmp pad1
        jmp y--, n3
        mov x, isr
        set y, 7
        n3b:
        wait 1 gpio 8
        in pins, 1
        wait 0 gpio 8
        in pins, 1
        skip !flag 4
        jmp pad1
        jmp y--, n3b
        pad1:
        jmp !y, padded
        in null, 2
        jmp y--, pad1
        padded:
        mov y, isr
        skip flag 7
        mov x, isr
        mov osr, null
        ; Make the next n3 available before the corresponding n2.
        clr flag, 0
        skip !xneg
        set flag, 0
        mov x, x + x
        mov isr, x
        wait 1 gpio 8 [6]
        arrived:
        jmp pin, rising
        skip !flag 4
        jmp relay_end
        emit_pair:
        mov x, isr
        out null, 1
        skip !osre
        mov x, y
        skip !osre
        mov osr, null
        clr flag, 0
        skip !xneg
        set flag, 0
        mov x, x + x
        mov isr, x
        mov x, ~time
        jmp pin, hold_high
        nop [13]
        jmp pin, invalid
        wait 1 gpio 8
        mov x, x + time
        page 1
        mov pc, x
        hold_high:
        nop [13]
        jmp pin, high_ok
        invalid:
        set flag, 1
        jmp invalid
        high_ok:
        wait 0 gpio 8
        mov x, x + time
        page 1
        mov pc, x
        rising:
        jmp emit_pair [1]
        relay_end:
        ljmp capture''')

    c.at(1)
    if not b:
        for i in range(60):
            c('jmp relay_ok' if 17 <= i <= 41 else 'jmp relay_bad')
        c('''relay_bad:
        set flag, 1
        jmp relay_bad
        relay_ok:
        ljmp arrived''')
        c.at(2)
    if b:
        c('''packed:
        wait 0 flag 1
        set x, 0
        mput mac.give, x
        ljmp monitor34''')
    c(f'''capture:
    ; First of our two planes. X holds the first 16, Y the rest.
    wait 1 flag {v}
    set y, 7
    half1:
    wait 1 gpio 8
    in pins, 1
    wait 0 gpio 8
    in pins, 1
    skip !flag 4
    jmp pad
    jmp y--, half1
    mov x, isr
    set y, 7
    half2:
    wait 1 gpio 8
    in pins, 1
    wait 0 gpio 8
    in pins, 1
    skip !flag 4
    jmp pad
    jmp y--, half2
    pad:
    jmp !y, ready
    in null, 2
    jmp y--, pad
    ready:
    mov y, isr
    skip flag 7
    mov x, isr
    ljmp plane_b''')

    # Second plane. No spare counter for a long second half.
    if b:
        c.at(2)
    onward = 'stream' if b else 'watch'
    c(f'''plane_b:
    ; The OSR count can count the first sixteen edges.
    mov osr, null
    loop_b:
    wait 1 gpio 8
    in pins, 1
    wait 0 gpio 8
    in pins, 1
    out null, 2
    skip !flag 4
    jmp align
    jmp !osre, loop_b
    mov osr, isr
    ljmp rest
    align:
    jmp !osre, shift
    mov osr, isr
    ljmp {onward}
    shift:
    in null, 2
    out null, 2
    jmp align''')
    if b:
        c('''monitor:
        ; Check the frame gap and time the header and first plane.
        ; Our OSR is empty until we start packing.
        out null, 16
        wait 1 gpio 8
        skip !flag 4
        jmp timing_error
        nop [9]
        jmp stamp
        monitor34:
        ; Rejoin on the first falling edge of plane 3.
        wait 1 gpio 8
        wait 0 gpio 8 [12]
        jmp stamp
        to_high:
        wait 1 gpio 8
        jmp measure
        to_low:
        wait 0 gpio 8
        jmp measure
        measure:
        ; Add TIME at +2 to the complement taken at +14.
        ; X = d-13 modulo 65536. Accept [25,50).
        mov x, x + time
        set y, 25
        skip x>=y
        jmp timing_error
        mov y, y + y
        skip x<y
        jmp timing_error
        nop [4]
        stamp:
        mov x, ~time [3]
        jmp !osre, watching34
        skip !flag 3
        jmp start_pack
        next_edge:
        jmp pin, to_low
        jmp to_high
        watching34:
        skip !flag 6
        jmp start_capture
        jmp next_edge
        start_pack:
        ljmp pack
        start_capture:
        ljmp capture
        timing_error:
        set flag, 1
        jmp timing_error''')
    else:
        c('''watch:
        ; A marker at CLK+26 gives a new reference even when
        ; the next edge has arrived before we sample at +62.
        wait 1 flag 3
        jmp pin, was_high
        skip !flag 5
        jmp ready7
        nop [5]
        jmp pin, bad
        nop [23]
        jmp pin, watch
        jmp bad
        was_high:
        nop [7]
        jmp pin, check_low
        jmp bad
        check_low:
        nop [23]
        jmp pin, bad
        jmp watch
        bad:
        set flag, 1
        jmp bad
        ready7:
        ljmp stream''')
    c.at(3)
    c('rest:')
    for i in range(7):
        c(f'''wait 1 gpio 8
        in pins, 1
        wait 0 gpio 8
        in pins, 1
        skip !flag 4
        jmp fill{7-i}''')
    c('wait 1 gpio 8\nin pins, 1\nwait 0 gpio 8\nin pins, 1\njmp send')
    for i in range(7,0,-1):
        c(f'fill{i}:\nin null, 2')
    c(f'send:\nljmp {onward}')

    c.at(4)
    c(f'''jmp zero
    jmp one
    stream:
    ; Plane 7. Emit the previous two planes, then reuse the
    ; vacated bits of X for our half of the p0 validity mask.
    wait 1 flag {v}
    rise:
    wait 1 gpio 8
    jmp emit
    fall:
    wait 0 gpio 8
    jmp emit
    emit:
    clr flag, {f}
    skip !xneg
    set flag, {f}
    mov x, x + x
    out pc, 1
    zero:
    clr flag, {f+1}
    jmp sent
    one:
    set flag, {f+1}
    jmp sent
    sent:
    skip !flag 4
    jmp final
    jmp !osre, normal
    mov osr, isr
    mov isr, x
    mov x, y
    mov y, isr
    nop [9]
    skip !flag {v}
    jmp add_y
    jmp tail
    add_y:
    mov y, ~y
    jmp y--, inc_y
    inc_y:
    mov y, ~y
    jmp tail
    normal:
    nop [13]
    skip !flag {v}
    jmp add_x
    jmp tail
    add_x:
    mov x, ~x
    jmp x--, inc_x
    inc_x:
    mov x, ~x
    tail:
    clr flag, {v}
    jmp pin, fall
    jmp rise
    final:
    ljmp count''')

    c.at(5)
    c('count:')
    for i in range(7,0,-1):
        c(f'jmp !osre, more{i}\njmp size{i}\nmore{i}:\nout null, 2')
    for i in range(8):
        c(f'size{i}:\nmov osr, y\nset y, {i} [{max(0, 2*i-2)}]\njmp counted')
    c(f'''counted:
    ; The final mask bit arrives by +26. Keep the first p0
    ; sample in X during the alignment of the last mask word.
    skip !flag {v}
    jmp set_last
    jmp aligned
    set_last:
    mov x, ~x
    jmp x--, inc_last
    inc_last:
    mov x, ~x
    aligned:
    mov isr, x
    wait 1 gpio 8
    mov x, pins
    page 6
    mov pc, y''')

    c.at(6)
    for i in range(7,-1,-1):
        c(f'jmp zeros{i}' if i else 'jmp zeros0 [3]')
    for i in range(7,0,-1):
        c(f'zeros{i}:\nin null, {2*i}\njmp zeros0 [1]')
    c('''zeros0:
    skip flag 7
    mov osr, isr
    ljmp verify''')

    # D-12 indexes 26..50. The lower addresses contain alignment
    # code. Check the old level at +37 before starting the next wait.
    assert c.pc == 6*64 + 26
    c('; Plane 8 clock interval table, 38 to 62 inclusive.')
    for _ in range(25):
        c('jmp measured')
    c('''bad_width:
    set flag, 1
    jmp bad_width
    measured:
    mov x, pins
    ljmp verify''')
    for _ in range(8):
        c('jmp bad_width')

    c.at(7)
    c(f'''jmp ok [2]
    jmp compare
    check:
    ; Check for early rising edges at +37, then time the wait.
    jmp pin, error
    wait 1 gpio 8 [4]
    mov x, x + time
    page 6
    mov pc, x
    verify:
    out pc, 1
    compare:
    skip {'xodd' if b else '!xodd'}
    jmp error
    ok:
    mov x, ~time
    jmp pin, falling
    skip !flag 7
    jmp long
    jmp y--, another
    jmp done
    another:
    jmp check [15]
    long:
    jmp !osre, another
    mov osr, isr
    clr flag, 7
    jmp check [13]
    falling:
    nop [18]
    jmp pin, held_high
    jmp error
    held_high:
    wait 0 gpio 8 [4]
    mov x, x + time
    page 6
    mov pc, x
    error:
    set flag, 1
    jmp error
    done:
    set flag, {f}''')
    if not b:
        c('''; Done at +22 from the last fall. Keep flag 4 set until
        ; +150. Engine 2 tests it at +1 from the next rise.
        nop [31]
        nop [31]
        nop [31]
        nop [30]
        clr flag, 4''')
    c('ljmp init')
    c.save()

if __name__ == '__main__':
    decoder()
    helper(False)
    helper(True)
