.program dshot
.pipelined
; DShot600 flight-controller output to one ESC (firmware-only, frozen v4 chip).
; A frame is 16 bits, MSB first: 11-bit throttle (0 = stop, 1-47 commands,
; 48-2047 throttle), 1 telemetry-request bit, 4-bit CRC
; (v ^ (v >> 4) ^ (v >> 8)) & 0xF over the first 12 bits. The host packs the
; frame; this program only sends it.
;
; One bit is 83 ticks: high 31, then the data bit for 31, then low 21.
;   a 0 is high 31 ticks (37.3% of the bit), a 1 is high 62 ticks (74.7%).
; At 50 MHz, CLKDIV = 0 (DShot600): bit 1.66 us (spec 1.667, -0.4%, 602 kbit/s),
;   T0H 0.62 us (spec 0.625, -0.8%), T1H 1.24 us (spec 1.25, -0.8%).
;   CLKDIV = 1 gives DShot300 and CLKDIV = 3 DShot150 with the same ratios.
; After a frame's last bit the line stays low for 23 + 32 x (Y + 1) ticks or
; more (Y = 15: 535 ticks, 10.7 us at DShot600), so the ESC sees the boundary.
; Config: set_base = out_base = the ESC signal pin, set_count = 1,
;   out_count = 1, shift left (MSB first), no autopull, PULL_THRESH = 16, Y = gap.
; Data: one frame per TX FIFO word (or by TX DMA from the packet RAM).
; The line is low while the FIFO is empty (the program waits in `pull`).
.wrap_target
    pull                        ; next frame; the line stays low while waiting
bit:
    set pins, 1         [30]    ; 31 ticks high: every bit starts high
    out pins, 1         [30]    ; 31 ticks of the data bit (high for a 1)
    set pins, 0         [18]    ; low for the rest of the bit ...
    jmp !osre, bit      [1]     ; ... 19 + 2 = 21 ticks (the delay is
                                ; explicit so the bit is 83 ticks at every
                                ; CLKDIV; v5 fetch pipeline, docs/isa.md 2.1a)
    mov x, y                    ; frame gap
gap:
    jmp x--, gap        [31]
.wrap
