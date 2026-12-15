.program jitter_tx
; Jitter test pattern: per TX FIFO word D (16 bits), raise CLK, wait, then
; raise SIG exactly D + 2 ticks after CLK, then drop both.
; Config: set_base = CLK pin, set_count = 2 (bit 0 = CLK, bit 1 = SIG = CLK+1).
; CLKDIV = 0 so one tick = one clock.
.wrap_target
    pull                    ; wait for the next delay word
    out x, 16               ; X = D
    set pins, 1             ; CLK rises (tick t)
dly:
    jmp x--, dly            ; D + 1 ticks
    set pins, 3             ; SIG rises (tick t + D + 2)
    set pins, 0      [3]    ; both low again
.wrap
