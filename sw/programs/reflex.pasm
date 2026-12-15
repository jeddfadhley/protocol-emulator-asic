.program reflex
; Pin-to-pin reflex: OUT (SET_BASE) goes high when IN (IN_BASE + 0) goes
; low, and low again when IN goes high. Used by the latency proof
; (formal/lat_reflex.v) and the bench (docs/reflex-bench.md), with IN =
; pin 11 and OUT = pin 9. Config: set_base = OUT, set_count = 1,
; in_base = IN. At CLKDIV 0, OUT rises exactly 3 clocks after the rising
; edge that first samples IN low.
loop:
    set pins, 0
    wait 0 pin 0
    set pins, 1
    wait 1 pin 0
    jmp loop
