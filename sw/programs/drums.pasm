.program drums
; The band's drum machine (engine 2): a kick and a noise pin, self-timed.
; A word: [15:14] kind (0 rest, 1 kick, 2 snare, 3 hat), [13:0] G: the hit
; starts after a gap of G units of 1,027 ticks (+1). Config: set_base = the
; kick pin, out_base = the noise pin (out_count 1), CRCPOLY 0x8005 with
; CRC_IN (the CRC unit is the noise source: a 16-bit LFSR stepped by
; `in null, 1`).
;   kick:  a square wave whose half period grows 2,048 -> 10,496 ticks, 768
;          at a time (244 Hz down to 48 Hz in 151 ms: the pitch drop). It
;          stays under a 16th note at 95 bpm (158 ms), so no hit is lost.
;   snare: noise bursts, one sample every 8 kHz-ish; each sample the pin
;          follows the noise for w ticks and is low for the rest, and w
;          shrinks by 1 every 15 samples: the loudness fades out (decay).
;   hat:   the same with a 4x faster sample rate and a shorter fade.
.pipelined
.trap go                    ; the zero-gap path is a resident target
top:
    pull
    out isr, 2              ; kind
    out x, 14               ; gap
gap:
    jmp !x, go
    set y, 30 [31]          ; 32 + 31*32 + 2 + 1 = 1,027 clocks per gap unit
inner:
    jmp y--, inner [31]
    jmp x--, gap [1]
go:
    mov y, isr
    jmp !y, top
    jmp y--, n1
n1:
    jmp !y, gk [1]
    jmp y--, n2
n2:
    jmp !y, gs [1]
    ljmp hat [1]
gk: ljmp kick [1]
gs: ljmp snare [1]
again:
    jmp top                 ; cached return: top can pull on the very next tick
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
kick:
    set x, 16
    mov x, ::x              ; bit-reverse 16 to 2,048
    mov isr, x              ; h
    set x, 24
    mov x, x + x
    mov x, x + x
    mov x, x + x
    mov x, x + x
    mov x, x + x            ; 768
    mov osr, x              ; dh
    set x, 20
    mov x, x + x
    set y, 1
    mov x, x + y            ; 41
    mov x, x + x
    mov x, x + x
    mov x, x + x
    mov x, x + x
    mov x, x + x
    mov x, x + x
    mov x, x + x
    mov x, x + x            ; final h = 41*256 = 10,496
    mov crc, x
    mov x, isr
    jmp kloop [1]
kgrow:
    mov y, osr
    mov x, x + y
    mov isr, x
kloop:
    set pins, 1
k1: jmp x--, k1
    mov x, isr
    set pins, 0
k2: jmp x--, k2
    mov x, isr
    mov y, crc [1]
    jmp x!=y, kgrow [1]     ; eight low-tail ticks before the next rise
    ljmp again [1]
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
snare:                      ; w from 62, a sample every 124 + 13 ticks
    set x, 31
    mov crc, x              ; noise seed
    set x, 1
    mov isr, x
    in null, 1
    mov pins, ::crc         ; first sample, five ticks after entry
    set x, 31
    mov x, x + x
    mov osr, x              ; w = 62
    set x, 28
    mov x, x + x            ; w - 6: the first width setup takes seven ticks
    jmp sw [1]
sstage:
    set x, 1
    mov isr, x
ssamp:
    in null, 1
    mov pins, ::crc
    mov x, osr
sw: jmp x--, sw
    mov pins, null
    mov y, osr
    mov y, ~y
    set x, 31
    mov x, x + x
    mov x, x + x            ; 124
    mov x, x + y            ; 124 - w - 1
sr: jmp x--, sr
    mov x, isr
    skip xneg
    jmp ssamp [1]            ; same four control ticks on each repeated sample
    mov x, osr [1]
    jmp x--, scont [1]       ; combine the width test and decrement
    ljmp again [1]           ; return via page zero's cached jump to top
scont:
    mov osr, x
    jmp sstage [1]
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
    mov y, y
hat:                        ; w from 36, a sample every 48 + 13 ticks
    set x, 31
    mov crc, x              ; noise seed
    set x, 1
    mov isr, x
    in null, 1
    mov pins, ::crc         ; first sample, five ticks after entry
    set x, 18
    mov x, x + x
    mov osr, x              ; w = 36
    set x, 15
    mov x, x + x            ; w - 6: the first width setup takes seven ticks
    jmp hw [1]
hstage:
    set x, 1
    mov isr, x
hsamp:
    in null, 1
    mov pins, ::crc
    mov x, osr
hw: jmp x--, hw
    mov pins, null
    mov y, osr
    mov y, ~y
    set x, 24
    mov x, x + x            ; 48
    mov x, x + y
hr: jmp x--, hr
    mov x, isr
    skip xneg
    jmp hsamp [1]            ; same four control ticks on each repeated sample
    mov x, osr [1]
    jmp x--, hcont [1]       ; combine the width test and decrement
    ljmp again [1]           ; return via page zero's cached jump to top
hcont:
    mov osr, x
    jmp hstage [1]
