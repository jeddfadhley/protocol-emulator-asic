; RC-5 transmitter (bi-phase / Manchester), active-high output (LED drive
; without carrier): a 1 is space-then-mark (low, high), a 0 is mark-then-space.
;
; Host config: CLKDIV = 1779 (1 tick = 1780 clocks = 35.6 us at 50 MHz), so a
; half bit = 25 ticks = 44,500 clocks = 890 us, one bit = 1.78 ms.
; out_base = set_base = TX pin, out_count = 1, set_count = 1, MSB-first OUT.
; Host pushes one word per frame: the 14 frame bits (S1 S2 T A4..A0 C5..C0)
; in bits 15..2. The line idles low.
.wrap_target
    pull block              ; wait for a frame (line low)
    set y, 13               ; 14 bits
bit:
    out x, 1                ; 1 tick   (end of previous bit's second half)
    mov pins, ~x    [24]    ; first half: 25 ticks
    mov pins, x     [22]    ; second half: 23 ...
    jmp y--, bit            ; ... + 1 + 1 (out) = 25 ticks
    nop                     ; last bit: 23 + 1 + 1 = 25 ticks
    set pins, 0             ; back to idle (low)
    set x, 29               ; inter-frame gap: 30 x 5 = 150 ticks (3 bits)
gap:
    jmp x--, gap    [4]
.wrap
