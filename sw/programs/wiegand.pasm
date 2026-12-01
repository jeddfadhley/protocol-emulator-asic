.program wiegand
; Wiegand card-reader receiver (access-control readers: HID Prox and the
; many readers that copy its output). Written after the hardware was frozen.
;
; Two lines, D0 and D1, idle high. Each bit is a short low pulse (20-100 us,
; typically 50 us) on D0 for a 0 or on D1 for a 1, the pulses 200 us to
; 20 ms apart (typically 1-2 ms). There is no length field and no end
; marker: a frame ends when the lines stay quiet. Any length is received
; (26-bit H10301, 34-bit, 35-bit Corporate 1000, ...), up to 32767 bits.
;
; v4: `wake !pin` (JMP_PIN = D1) lets one wait on D0 also end when D1
; goes low, so the engine waits for "a pulse on either line" in one tick.
; The bit value is then simply D0's level: low for a D0 pulse, high for a
; D1 pulse. The wait for the next bit has a timeout; when it expires the
; frame has ended (the trap). While idle there is no timeout, so an idle
; reader produces nothing.
;
; One tick = 1 us: CLKDIV = 49 at 50 MHz. TIMEOUT = 25000: the frame ends
; 25 ms after the last pulse, longer than the 20 ms the slowest readers
; leave between bits.
; Pins: D0 = in_base (ui_in[0]), D1 = in_base + 1 = jmp_pin (ui_in[1]).
; Config: autopush at 15 (shift left, the first bit ends up as the MSB).
;
; Output per frame (an RX DMA into the packet RAM keeps up with any reader):
;   data words: 15 bits each, the first received bit at [14], bit 15 = 0;
;   the last data word holds the remaining 0-14 bits, right-aligned
;   (it is pushed even when empty);
;   an end word 0xFFFF - n (bit 15 = 1) where n is the number of bits.
; The host splits the stream at end words and checks the parity bits.
; No glitch filter: any low pulse the input synchronizer sees counts as a
; bit (readers drive these lines hard, and inputs normally have an RC filter).
.trap frame_end
.wrap_target
    mov x, ~null                ; X = 0xFFFF; it counts down one per bit
    wake !pin                   ; D1 going low also ends the next wait
    wait 0 pin 0                ; D0 low: the first bit (no timeout while idle)
bit:
    in pins, 1                  ; D0: 0 during a D0 pulse, 1 during a D1 pulse
    jmp x--, high               ; count the bit (X is never 0 here: always continues)
high:
    wait 1 pin 0                ; the pulse ends: D0 ...
    wait 1 pin 1                ; ... and D1 are both high again
    wake !pin
    wait 0 pin 0 timeout        ; the next pulse, or quiet for TIMEOUT: frame over (trap)
    jmp bit
frame_end:
    push                        ; the last 0-14 bits
    mov isr, x                  ; 0xFFFF - n: bit 15 marks the end of the frame
    push
.wrap
