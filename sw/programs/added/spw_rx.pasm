.program spw_rx
; SpaceWire receiver (Data-Strobe decoding), not shipped. Each bit changes
; exactly one of D and S (ECSS-E-ST-50-12C 6.3.1), so, as in quadrature.pasm,
; each of the four (D, S) states waits for D to change and `wake` ends the
; wait if S changes first; `jmp pin` (S) then gives the next state. The bit
; is the new D level: `in pins, 1` records it. Bits are pushed 16 a word,
; first bit in bit 0 (in_right, autopush 16); the host finds the characters,
; checks parity and decodes them (clauses 7.2-7.4).
; A bit takes 4 ticks, except S falling from (D,S) = (0,1), which takes 5.
; The waits are level waits, so a bit that arrives while the program is
; still busy with the previous one is taken at once; what breaks it is a
; second change before the first is sampled.
; Start: the levels on the wires are read once (the line should be idle).
; Config: in_base = D pin, jmp_pin = S pin, in_right, autopush,
; push_thresh 16, out_right, CLKDIV 0.
start:
    mov osr, pins
    out x, 1                    ; X = D
    jmp pin, s_hi
    jmp !x, s00
    jmp s10
s_hi:
    jmp !x, s01
    jmp s11
s01:
    wake !pin                   ; S falls: 01 -> 00
    wait 1 pin 0                ; D rises: 01 -> 11
    in pins, 1
    jmp pin, s11
    jmp s00
s11:
    wake !pin                   ; S falls: 11 -> 10
    wait 0 pin 0                ; D falls: 11 -> 01
    in pins, 1
    jmp pin, s01
.wrap_target
s10:
    wake pin                    ; S rises: 10 -> 11
    wait 0 pin 0                ; D falls: 10 -> 00
    in pins, 1
    jmp pin, s11
s00:
    wake pin                    ; S rises: 00 -> 01
    wait 1 pin 0                ; D rises: 00 -> 10
    in pins, 1
    jmp pin, s01
.wrap                           ; (D rose: 00 -> 10, free)
