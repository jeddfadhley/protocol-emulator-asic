; SQUISH sender. CLKDIV 0: 1 tick = 1 clock = 20 ns, unit u = 5 ticks.
; Config: OUT_BASE = IN_BASE = 0, OUT_COUNT = 1, MSB-first, autopull at 16,
; autopush off, CTRL.LOOPBACK on (so `pins` reads back the level we drive).
; FIFO: one word n (number of bytes), then the bytes, two per word, the first
; in bits 15:8 (odd n: the last word's low byte is ignored).
;
; Y   = length of the symbol now on the wire, minus 8 (0..8)
; ISR = data bits still to send
; Flip to flip = 1 (flip) + 1 (mov) + 5*(Y+1) (loop) + 33 = 5*(Y+8) ticks.
.program squish_tx
.define REF 4               ; length 12
.define TOP 8               ; length 16
.wrap_target
top:
    pull                    ; n; the wire rests here
    mov isr, osr
    in null, 3              ; ISR = 8n = number of bits
    pull                    ; first two bytes are here before the first flip
    set y, REF              ; symbol 1: the reference
flip:
    mov pins, ~pins         ; every flip but the closing one
    mov x, y
hold:
    jmp x--, hold    [4]    ; 5 * (Y + 1)
                            ; ---- 33 ticks to the next flip, on every path
    set x, TOP              ; 1
    skip x!=y               ; 2
    set y, 0                ; 3   wall 16 is treated like wall 8
    jmp !y, snap            ; 4
    mov x, isr              ; 5
    jmp x--, more           ; 6
    nop              [26]   ; 33  no bits left: close the message
    mov pins, ~pins         ; closing flip
    set x, 9
gap:
    jmp x--, gap     [31]   ; 320 ticks still (the spec asks for 250)
    jmp top
more:
    mov isr, x              ; 7
    out x, 1                ; 8   next bit (autopull every 16)
    skip xodd               ; 9
    mov x, ~null            ; 10  X = +1 for a 1, -1 for a 0
    mov y, y + x            ; 11
    jmp flip         [21]   ; 33
snap:
    set y, REF       [27]   ; 32
    jmp flip                ; 33
.wrap
