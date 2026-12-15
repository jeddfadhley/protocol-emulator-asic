.program ws2812
; WS2812 / NeoPixel LED driver. Every bit is 11 ticks, whatever the data:
; 3 ticks high, then 3 ticks of the data bit, then 5 ticks low. A 0 is 3
; high + 8 low, a 1 is 6 high + 5 low. The engine never branches, so no
; data can move a pin write (the timing tool does not flag it); data only
; chooses the level of the middle write.
; At 50 MHz use CLKDIV 5 (120 ns ticks): 0 = 360/960 ns, 1 = 720/600 ns,
; 1.32 us a bit, inside the WS2812B V5 datasheet (T0H 220-380, T1H
; 580-1000, T0L and T1L 580-1000 ns) and the earlier WS2812B and WS2812
; +-150 ns windows (docs/spec-audit.md).
; Config: out_base = data pin (out_count 1, the default), autopull, shift
; left, pull_thresh 8 (one GRB byte per word in bits [15:8]) or 16 (two
; bytes per word). The engine waits for data with the line low, which
; latches the LEDs.
.wrap_target
    out x, 1            [3]     ; low tail of the previous bit (4 ticks)
    mov pins, ~null     [2]     ; high 3
    mov pins, x         [2]     ; the bit: 3 ticks
    mov pins, null              ; low 1 (+4 in the out: 5)
.wrap
