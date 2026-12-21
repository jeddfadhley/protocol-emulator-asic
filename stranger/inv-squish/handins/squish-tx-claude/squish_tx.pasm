.program squish_tx
; SQUISH sender. CLKDIV 0: one tick = one clock = one sample; unit = 5 ticks.
; Wire 0 (DATA) on pin 0 (OUT_BASE 0, OUT_COUNT 1).
; Host feeds, per message (via DMA from the packet RAM): N (byte count), then
; the N bytes, one per word (raw value 0..255).
;
; Registers:  Y   = p - 6  (p = length in units of the symbol now on the wire)
;             ISR = ~(wire level)   (so "mov pins, isr" flips the wire)
;             CRC = bytes still to pull (used as a spare register)
;             OSR = current byte, MSB first (OSR count tells bits left)
;             X   = scratch / delay counter
;
; Every flip is "mov pins, isr" at the top of `sym` (or the closing one in
; `done`). From one flip to the next: 3 + 5(Y+1) + 22 = 5Y + 30 = 5p clocks
; on every path (wall test, snap, bit with or without a byte pull, close).
.define Y12 6           ; p = 12
.define W8 2            ; p = 8
.define W16 10          ; p = 16
    mov isr, ~isr           ; wire idles at 0, ISR = ~0
.wrap_target
idle:
    pull                    ; N (blocking): a message is ready
    out x, 16               ; X = N, OSR empty
    mov crc, x              ; bytes left to pull
    set y, Y12              ; symbol 1: the reference, length 12
sym:
    mov pins, isr           ; FLIP: start of this symbol            t = 0
    mov isr, ~isr
    mov x, y
dl: jmp x--, dl [4]         ; 5(Y+1) clocks                         D0 = 5Y+8
    set x, W8               ; D0+0
    skip x!=y
    jmp snap8               ; D0+2, runs only when p == 8
    set x, W16
    skip x!=y
    jmp snap16              ; D0+5, runs only when p == 16
    jmp !osre, havebits     ; D0+6: bits left in this byte?
    mov x, crc              ; D0+7
    jmp !x, done            ; D0+8: no bytes left -> closing flip
    jmp x--, dec            ; D0+9 (always taken, X != 0)
dec:
    mov crc, x              ; D0+10
    pull                    ; D0+11 (the DMA has filled the FIFO: no stall)
    out null, 8             ; D0+12 drop the empty high byte
    jmp bitgo               ; D0+13
havebits:
    jmp bitgo [6]           ; D0+7..13
bitgo:
    out x, 1                ; D0+14 X = next bit
    jmp y--, b1             ; D0+15 p - 1
b1: mov y, y + x            ; D0+16
    mov y, y + x            ; D0+17 p - 1 + 2 bit
    jmp sym [3]             ; D0+18..21, flip at D0+22 = 5p
snap8:
    jmp snap16 [2]          ; D0+3..5
snap16:
    set y, Y12              ; D0+6 the snap: length 12, no data
    jmp sym [14]            ; D0+7..21, flip at D0+22
done:
    nop [12]                ; D0+9..21
    mov pins, isr           ; D0+22: closing FLIP
    mov isr, ~isr
    set x, 31
gap: jmp x--, gap [9]       ; 320 clocks of stillness before the next message
.wrap
