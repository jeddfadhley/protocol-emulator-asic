; S/PDIF transmitter (engine 0), IEC 60958 consumer, 2 ch, 48 kHz, 24-bit words.
;
; Timing: engine 1 (metronome.pasm) raises flag 0 at every UI boundary.
; Every UI here starts with "wait 1 flag 0" (W). The pin write of a UI is
; always the 2nd instruction after its W, so every edge is a fixed 3 clocks
; after the metronome's tick. At most 7 ticks follow a W before the next W,
; so the next W is always waiting before its flag arrives (UI >= 8 clocks).
;
; Line level: idle and before every preamble the line is 0 (L0). Preambles
; are therefore absolute levels (Z 11101000, X 11100010, Y 11100100).
; Slot 31 (P) ends at L0 by forcing the pin to 0 at its middle: that is
; exactly even parity over slots 4-31 (28 slot-start transitions + ones).
;
; Config: CLKDIV 0; OUT_BASE = SET_BASE = IN_BASE = 8, OUT_COUNT = SET_COUNT
; = 1; CTRL.LOOPBACK (mov pins, ~pins toggles pin 8); OUT_RIGHT; PULL_THRESH
; 16; SHIFT.CRC_IN + CRC32 with both polynomials 0, so {V,H} is a 32-bit
; shift register stepped by "in null, 1": V[15] is this frame's C bit.
;
; Data (TX FIFO, filled by DMA): two words per subframe.
;   word A: bit 0 = 1 (valid frame; 0 = end marker), bits 1-15 = audio 0-14
;   word B: bits 6-14 = audio 15-23, bit 15 = V
; Y = (192 - n) mod 192, n = frame index in the block (Y = 0: Z frame).

.program spdif_tx
start:
    set pins, 0
idle:                           ; stream start: begin at a UI boundary once data is there
    wait 1 flag 0
    skip txdata
    jmp idle
    jmp pre1
halt:                           ; end marker: hold the line (it is 1, after the final transition)
    jmp halt

.wrap_target
pre1:                           ; ---- subframe 1 preamble, UI 0
    wait 1 flag 0
    nop
    set pins, 1
    pull block                  ; word A
    out x, 1                    ; valid flag
    jmp !x, halt
    set x, 11
    mov isr, x                  ; ISR = 11, bit-reversed = 0xD000 (C bits 32, 33, 35)
    wait 1 flag 0               ; UI 1
    set x, 5
    mov x, x + x
    mov x, x + x
    mov x, x + x
    mov x, x + x                ; X = 80
    wait 1 flag 0               ; UI 2
    mov x, x + x                ; X = 160: Y = 160 is frame 32
    skip x!=y
    mov crc, ::isr              ; frame 32: V = 0xD000, H is 0 by now
    wait 1 flag 0               ; UI 3
    nop
    set pins, 0
    ljmp !y, zpre               ; frame 0 of the block: preamble Z (2 ticks either way)
    wait 1 flag 0               ; X: UI 4
    wait 1 flag 0               ; UI 5
    wait 1 flag 0               ; UI 6
    nop
    set pins, 1
    wait 1 flag 0               ; UI 7
    nop
    set pins, 0
sub1:                           ; ---- subframe 1, slots 4-31
s1a:
    wait 1 flag 0
    out x, 1
    mov pins, ~pins             ; slot start
    wait 1 flag 0
    skip !xodd
    mov pins, ~pins             ; middle, if the bit is 1
    jmp !osre, s1a
    pull block                  ; word B
    out null, 6
s1b:
    wait 1 flag 0
    out x, 1
    mov pins, ~pins
    wait 1 flag 0
    skip !xodd
    mov pins, ~pins
    jmp !osre, s1b              ; audio 15-23, then V
    mov x, crc                  ; C = X[15]
    wait 1 flag 0               ; slot 29, U = 0
    nop
    mov pins, ~pins
    wait 1 flag 0
    wait 1 flag 0               ; slot 30, C
    nop
    mov pins, ~pins
    wait 1 flag 0
    skip !xneg
    mov pins, ~pins
    wait 1 flag 0               ; slot 31, P
    nop
    mov pins, ~pins
    wait 1 flag 0
    nop
    set pins, 0                 ; end at L0 = even parity
pre2:                           ; ---- subframe 2 preamble Y
    wait 1 flag 0               ; UI 0
    nop
    set pins, 1
    pull block                  ; word A
    out null, 1                 ; valid flag (always 1 here)
    wait 1 flag 0               ; UI 1
    wait 1 flag 0               ; UI 2
    wait 1 flag 0               ; UI 3
    nop
    set pins, 0
    wait 1 flag 0               ; UI 4
    wait 1 flag 0               ; UI 5
    nop
    set pins, 1
    wait 1 flag 0               ; UI 6
    nop
    set pins, 0
    wait 1 flag 0               ; UI 7
sub2:                           ; ---- subframe 2, slots 4-31
s2a:
    wait 1 flag 0
    out x, 1
    mov pins, ~pins
    wait 1 flag 0
    skip !xodd
    mov pins, ~pins
    jmp !osre, s2a
    pull block
    out null, 6
s2b:
    wait 1 flag 0
    out x, 1
    mov pins, ~pins
    wait 1 flag 0
    skip !xodd
    mov pins, ~pins
    jmp !osre, s2b
    mov x, crc
    wait 1 flag 0               ; slot 29, U = 0
    nop
    mov pins, ~pins
    wait 1 flag 0
    wait 1 flag 0               ; slot 30, C
    nop
    mov pins, ~pins
    wait 1 flag 0
    skip !xneg
    mov pins, ~pins
    wait 1 flag 0               ; slot 31, P
    nop
    mov pins, ~pins
    in null, 1                  ; next frame's C bit into V[15]
    jmp y--, endf               ; next frame index (same time either way)
endf:
    wait 1 flag 0
    nop
    set pins, 0
.wrap

zpre:                           ; ---- Z: rest of UI 3, then UIs 4-7
    set x, 16
    mov x, x + x
    mov x, x + x                ; X = 0x40
    wait 1 flag 0               ; UI 4
    nop
    set pins, 1
    mov crc, x
    mov crc, crc swap           ; H = 0x0040 (C bit 25)
    set x, 4
    mov crc, ::x                ; V = 0x2000 (C bit 2)
    set y, 3
    wait 1 flag 0               ; UI 5
    nop
    set pins, 0
    mov y, y + y
    mov y, y + y
    mov y, y + y
    mov y, y + y
    mov y, y + y                ; Y = 96
    wait 1 flag 0               ; UI 6
    mov y, y + y                ; Y = 192 (191 after this frame's y--)
    wait 1 flag 0               ; UI 7
    ljmp sub1
