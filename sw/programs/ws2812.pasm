.program ws2812
; WS2812 / NeoPixel LED driver: a 0 is 3 ticks high + 7 low, a 1 is 6 high
; + 5 low. At 50 MHz use CLKDIV 5 (120 ns ticks): 0 = 360/840 ns, 1 =
; 720/600 ns, inside the WS2812B V5 datasheet (T0H 220-380, T1H 580-1000,
; T0L and T1L 580-1000 ns) and the earlier WS2812B and WS2812 +-150 ns
; windows (docs/spec-audit.md). A 1 had 4 low ticks (480 ns) before the
; spec audit, under the V5 minimum of 580 ns.
; The bit period depends on the data: 1.20 us for a 0, 1.32 us for a 1.
; Config: side_base = data pin, autopull, shift left, pull_thresh 8
; (one GRB byte per word in bits [15:8]) or 16 (two bytes per word).
; The line stays low while the FIFO is empty, which latches the LEDs.
.side_set 1
.wrap_target
bitloop:
    out x, 1            side 0 [2]  ; low tail of the previous bit (3 ticks)
    jmp !x, zero        side 1 [2]  ; high for 3 ticks
    nop                 side 1 [2]  ; a 1: stay high 3 more (6)
    jmp bitloop         side 0 [1]  ; then low 2 (+3 in the out: 5)
zero:
    nop                 side 0 [2]  ; a 0: low 3
    nop                 side 0      ; and 1 more (+3 in the out: 7)
.wrap
