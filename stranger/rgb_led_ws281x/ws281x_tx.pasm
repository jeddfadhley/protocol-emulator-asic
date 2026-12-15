.program ws281x_tx
; WS281x (NeoPixel) transmitter. CLKDIV = 0 at 50 MHz: 1 tick = 20 ns.
; One bit = 60 ticks (1.2 us): high 20, then the data bit for 20, then low 20.
;   a 0 is 0.4 us high / 0.8 us low, a 1 is 0.8 us high / 0.4 us low.
; The last bit of each byte has 4 extra low ticks (byte overhead), 64 ticks.
; Data: one TX FIFO word per byte, shift left (MSB first):
;   bits 15..8 = the byte (sent MSB first), bit 7 = 1 if this byte ends a
;   frame (a latch/RESET follows), bits 6..0 ignored.
; After a frame's last byte the line stays low for 1 + 32 x (Y + 1) ticks
; (Y = 127: 4097 ticks, 82 us > the 50 us RESET).
; Config: out_base = set_base = DIN pin, out_count = 1, set_count = 1,
;   shift left, no autopull, Y = gap count. The line idles low (PIN_OUT 0).
.wrap_target
byte:
    pull                    ; next byte (line low while waiting)
    set x, 7
bit:
    set pins, 1     [19]    ; 20 ticks high: every bit starts high
    out pins, 1     [19]    ; 20 ticks of the data bit
    set pins, 0     [18]    ; low: 19 ticks here ...
    jmp x--, bit            ; ... + 1 = 20 (last bit: + out, jmp, pull, set)
    out x, 1                ; end-of-frame flag
    jmp !x, byte            ; more bytes in this frame
    mov x, y                ; RESET gap
gap:
    jmp x--, gap    [31]
.wrap
