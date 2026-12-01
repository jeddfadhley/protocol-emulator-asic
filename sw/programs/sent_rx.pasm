.program sent_rx
; SAE J2716 SENT receiver (Single Edge Nibble Transmission, automotive
; sensors). Written after the hardware was frozen: firmware only (v4 add).
;
; A SENT sensor pulls the line low for about 5 clock ticks at the start of
; every nibble; the value is in the time from one falling edge to the next:
; a calibration (sync) pulse of 56 ticks, a status nibble, 6 data nibbles
; and a CRC nibble of 12 + value ticks each (value 0-15), and an optional
; pause pulse. The sensor's tick is nominally 3 us (allowed 3-90 us) and may
; be off by up to +-20%, so the receiver must measure the sync pulse and
; scale everything by it.
;
; The engine measures every falling-edge-to-falling-edge interval to one
; engine tick, with no gaps (each edge's TIME both ends one interval and
; starts the next), and pushes it. The host finds the sync pulse, takes its
; length / 56 as the sensor's tick, turns the other intervals into nibbles
; and checks the CRC (sw/pemu/more/sent.py).
;
; With CLKDIV = tick_us - 1 at 50 MHz one SENT tick is 50 engine ticks
; (3 us tick: CLKDIV = 2, 60 ns resolution); the longest interval (a
; 768-tick pause pulse, +20%) is 46,080 engine ticks, under the 16-bit TIME.
; Config: in_base = SENT pin (with the sensor's pull-up), autopush at 16.
; Words: the interval in engine ticks. The first word after a start is
; meaningless (no previous edge).
.wrap_target
    wait 0 edge 0               ; a falling edge: tick E
    mov x, y                    ; E+1: X = ~(E' + 2), E' = the previous edge
    mov y, ~time                ; E+2: Y = ~(E + 2), for the next interval
    mov x, x + time             ; E+3: X = (E + 3) + ~(E' + 2) = E - E'
    in x, 16                    ; push the interval
.wrap
