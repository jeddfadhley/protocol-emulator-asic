.program ws2812
; WS2812 / NeoPixel LED driver, 10 ticks a bit: a 0 is 3 high + 7 low,
; a 1 is 6 high + 4 low. At 50 MHz use CLKDIV 5 (120 ns ticks, 1.2 us bits):
; 0 = 360/840 ns, 1 = 720/480 ns, inside the +-150 ns windows of both the
; WS2812 datasheet (350/800, 700/600 ns) and the WS2812B (400/850, 800/450).
; Both paths write the pin on the same ticks: the timing is fixed.
; Config: side_base = data pin, autopull, shift left, pull_thresh 8
; (one GRB byte per word in bits [15:8]) or 16 (two bytes per word).
; The line stays low while the FIFO is empty, which latches the LEDs.
.side_set 1
.wrap_target
bitloop:
    out x, 1            side 0 [2]  ; low tail of the previous bit (3 ticks)
    jmp !x, zero        side 1 [2]  ; high for 3 ticks
    nop                 side 1 [2]  ; a 1: stay high 3 more (6)
    jmp bitloop         side 0      ; then low 1 (+3 in the out: 4)
zero:
    nop                 side 0 [2]  ; a 0: low 3
    nop                 side 0      ; and 1 more (+3 in the out: 7)
.wrap
