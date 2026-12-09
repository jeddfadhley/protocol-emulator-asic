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
top:
    pull
    out isr, 2              ; kind
    out x, 14               ; gap
gap:
    jmp !x, go
    set y, 31
inner:
    jmp y--, inner [31]
    jmp x--, gap
go:
    mov y, isr
    jmp !y, top
    jmp y--, n1
n1:
    jmp !y, gk
    jmp y--, n2
n2:
    jmp !y, gs
    ljmp hat
gk: ljmp kick
gs: ljmp snare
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
    mov y, y
kick:
    set x, 16
    mov x, x + x
    mov x, x + x
    mov x, x + x
    mov x, x + x
    mov x, x + x
    mov x, x + x
    mov x, x + x            ; 2,048
    mov isr, x              ; h
    set x, 24
    mov x, x + x
    mov x, x + x
    mov x, x + x
    mov x, x + x
    mov x, x + x            ; 768
    mov osr, x              ; dh
    set x, 22
    mov x, x + x
    mov x, x + x
    mov x, x + x
    mov x, x + x
    mov x, x + x
    mov x, x + x
    mov x, x + x
    mov x, x + x
    mov x, x + x            ; 11,264
    mov crc, x              ; hmax
kloop:
    mov x, isr
    set pins, 1
k1: jmp x--, k1
    mov x, isr
    set pins, 0
k2: jmp x--, k2
    mov x, isr
    mov y, osr
    mov x, x + y
    mov isr, x
    mov y, crc
    skip x>=y
    jmp kloop
    ljmp top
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
    mov x, x + x
    mov osr, x              ; w = 62
    set x, 31
    mov x, ::x              ; 0xF800: the noise seed (the output bit, CRC[15], is 1 at once)
    mov crc, x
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
    skip !xneg
    jmp sdec
    jmp ssamp
sdec:
    mov x, osr
    set y, 0
    mov y, ~y
    mov x, x + y
    mov osr, x
    skip !xneg
    jmp sexit
    jmp sstage
sexit:
    ljmp top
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
hat:                        ; w from 36, a sample every 48 + 13 ticks
    set x, 18
    mov x, x + x
    mov osr, x              ; w = 36
    set x, 31
    mov x, ::x              ; 0xF800, as for the snare
    mov crc, x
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
    skip !xneg
    jmp hdec
    jmp hsamp
hdec:
    mov x, osr
    set y, 0
    mov y, ~y
    mov x, x + y
    mov osr, x
    skip !xneg
    jmp hexit
    jmp hstage
hexit:
    ljmp top
