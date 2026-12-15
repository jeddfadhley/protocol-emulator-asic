; LIRC raw pulse/space transmitter. Engine 0, CLKDIV 49: one tick = 50 clocks
; = 1 us at 50 MHz. Side-set (1 bit) drives the IR line, pin 8 (uo_out[0]).
; The host streams 16-bit values: p0, s0, ..., pN, gap, p0', ... The stream
; strictly alternates high/low, so the firmware just alternates.
; Y = 0xFFFC (-4), set by the host in setup.
; Each phase: out (1) + add (1) + loop (x+1 = v-3) + pull (1) = v ticks.
.side_set 1
    pull            side 0      ; idle low until the first value arrives
.wrap_target
    out x, 16       side 1      ; pulse starts on this tick
    mov x, x + y    side 1      ; x = v - 4
hloop:
    jmp x--, hloop  side 1      ; v - 3 ticks
    pull            side 1      ; next value (a space/gap), 1 tick
    out x, 16       side 0      ; space starts on this tick
    mov x, x + y    side 0
lloop:
    jmp x--, lloop  side 0
    pull            side 0      ; next pulse; after the last gap it stalls low
.wrap
