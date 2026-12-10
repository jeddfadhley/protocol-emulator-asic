.program led_grid
; Video demo for the Basys 3 LEDs: one data pin and one beat pin per engine.
; Every slot is exactly 306 ticks. The data pin can change only at the start
; of a slot (the `out`); the beat pin is high for the first 80 ticks of every
; slot, so the eye sees when a change is allowed. X holds the 8-bit pattern,
; sent LSB first and repeated forever. PULL_THRESH = 8, OUT_RIGHT, OUT_COUNT 1.
; At CLKDIV 65535 and 50 MHz a tick is 1.311 ms: a slot is 0.401 s.
.side_set 1
    mov osr, x          side 0
.wrap_target
bit:
    out pins, 1         side 1 [15]   ; the instant: data pin takes its bit
    set y, 2            side 1 [15]
on:
    jmp y--, on         side 1 [15]   ; 3 x 16
    set y, 12           side 0 [15]
off:
    jmp y--, off        side 0 [15]   ; 13 x 16
    jmp !osre, more     side 0        ; bits left: 1 tick here + 1 at more
    mov osr, x          side 0        ; else reload: 1 tick here + 1 below
.wrap
more:
    jmp bit             side 0
