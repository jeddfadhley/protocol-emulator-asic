.program rc5_tx
; RC-5 infrared remote-control transmitter, as an IR receiver module's output
; (active low: low while a 36 kHz burst would be seen; idles high).
;
; One tick is 1/32 of a half-bit: CLKDIV = 1388 at 50 MHz (1389 clocks per
; tick, 32 ticks = 44448 clocks = 888.96 us; RC-5's half-bit is 888.9 us).
; Config: out_base = set_base = IR pin, out_count = 1, set_count = 1, MSB first.
; The host idles the pin high (PIN_SET) before starting.
;
; Each TX FIFO word is one frame: bits 15..2 = S1 S2 T A4..A0 C5..C0
; (bits 1..0 unused), sent MSB first. Bit b: first half level b, second
; half level ~b (a 1 is space-then-burst: falling edge mid-bit).
;
; Every frame starts with 4 half-bits of idle: sigrok's ir_rc5 decoder takes
; the rising edge that ends a frame whose last bit is 1 as a new start bit,
; and it needs the next frame's first edge to come more than 2.5 half-bits
; later ("invalid distance") to drop that and restart on it.
.wrap_target
    pull block
    set pins, 1
    set y, 3
lead:
    jmp y--, lead      [31]     ; 4 x 32 ticks of idle
    set y, 13
bit:
    out x, 1
    mov pins, x        [31]     ; first half: 32 ticks
    mov pins, ~x       [29]     ; second half: 30 + jmp + out = 32 ticks
    jmp y--, bit
    set pins, 1                 ; back to idle (after a final 1: 31 ticks low)
.wrap
