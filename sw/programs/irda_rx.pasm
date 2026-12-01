.program irda_rx
; IrDA SIR receiver (IrDA 1.0 physical layer), 16 ticks per bit: the same
; CLKDIV as irda_tx. Written after the hardware was frozen: firmware only.
;
; The IR receiver module's output is low while light arrives: a 0 bit is a
; low pulse (3/16 of a bit) near the start of the bit, a 1 bit is no pulse.
; The start bit's pulse starts the frame. For each of the next 9 bits (8
; data bits, then the stop bit) the engine opens a window from 4 ticks
; before to 5 ticks after the bit's expected start and waits for a pulse
; (`wait 0 pin 0 timeout`, TIMEOUT = 9). A pulse is a 0, and the engine
; re-times the following bits from it; when the window times out, the trap
; records a 1. So the receiver follows the sender's clock on every 0 bit,
; and between 0s it allows the sender's bits to drift by -4..+5 ticks: a
; sender clock up to 4% fast or slow is received (measured with 0xFF, the
; worst case; IrDA requires senders to be within 0.87%).
;
; Config: in_base = RX pin (idle high, active-low pulses), in_right,
; TIMEOUT = 9, trap = `one`. Pulses must be at least one tick long, which
; 3/16-bit pulses always are; the fixed 1.6 us pulses some senders use at
; low baud rates need a faster tick than 16 per bit (not supported here).
; One word is pushed per byte: bits [7:0] = the data, bit 8 = the stop bit
; (0 means a pulse in the stop bit: a framing error), bits [15:9] = 0.
.trap one
start:
    mov osr, ~null              ; OSR = all 1s: `in osr, 1` records a 1
    wait 1 pin 0                ; the line is idle (not in a pulse) ...
    wait 0 pin 0                ; ... the start bit's pulse: tick P
    set y, 8                    ; P+1: 9 windows: 8 data bits and the stop bit
    jmp gap0                    ; P+2
window:
    wait 0 pin 0 timeout        ; from 4 ticks before the bit until 5 after
zero:                           ; a pulse at P: a 0, and the new timing reference
    in null, 1                  ; P+1
    jmp y--, gap0               ; P+2
done:
    in null, 7                  ; data in [7:0], stop bit in [8]
    push noblock
    jmp start
one:                            ; no pulse by P+5 (P = where it was expected)
    in osr, 1                   ; P+6
    jmp y--, gap1               ; P+7
    jmp done
gap0:
    nop              [4]        ; P+3 .. P+7
gap1:
    jmp window       [3]        ; P+8 .. P+11: the next window opens at P+12
