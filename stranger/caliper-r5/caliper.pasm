; Chinese-scale 24-bit caliper transmitter (fast mode), engine 0.
; CLKDIV 24: one tick = 25 clocks = 0.5 us at 50 MHz.
; side-set pin (SIDE_BASE 8) = CLK; OUT/SET pin 9 = DATA. OUT_RIGHT (LSB first).
; Host pushes three words per message: counts, negative, inch.
; One bit = 26 ticks = 13 us: CLK low 13 ticks, high 13 ticks.
; Packet start to packet start = 40000 ticks = 20.000 ms (host keeping up).
.program caliper
.side_set 1
.wrap_target
    pull block          side 0      ; counts
    mov y, osr          side 0
    pull block          side 0      ; negative
    mov x, osr          side 0
    pull block          side 0      ; inch -> OSR
    mov isr, null       side 0
    in osr, 1           side 0      ; ISR = u           (bit 23)
    in null, 2          side 0      ;                  (bits 22, 21)
    in x, 1             side 0      ; sign             (bit 20)
    in null, 4          side 0      ; ISR = u<<7 | s<<4 (bits 19..16 = 0)
    mov osr, y          side 0      ; OSR = counts, bits 0..15
    set x, 23           side 0
bitloop:
    out pins, 1         side 0 [12] ; DATA set while CLK low: 13 ticks low
    skip !osre          side 1      ; CLK rises; after 16 bits ...
    mov osr, isr        side 1      ; ... load the top 8 bits
    jmp x--, bitloop    side 1 [10] ; 13 ticks high in total
    set pins, 0         side 0 [1]  ; CLK falls after the 24th pulse; DATA to 0
    ; gap: X = 19676 = (19 << 10) | (6 << 5) | 28, loop 2 ticks per pass
    mov isr, null       side 0
    set x, 19           side 0
    in x, 5             side 0
    set x, 6            side 0
    in x, 5             side 0
    set x, 28           side 0
    in x, 5             side 0
    mov x, isr          side 0
gap:
    jmp x--, gap        side 0 [1]
.wrap
