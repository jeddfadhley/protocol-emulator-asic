.program dali
; DALI (IEC 62386) lighting-control bus: the chip is the controller (application
; controller) that talks to control gear (LED drivers, ballasts). Written
; after the hardware was frozen.
;
; The bus idles high; senders pull it low. Bits are Manchester coded at
; 1200 baud: a bit is two half bits of Te = 416.7 us, and a 1 is low then
; high (a 0 is high then low). A forward frame is a start bit (1), 16 bits
; MSB first (address byte, then command byte) and a stop condition (the bus
; high for 4 Te). A gear that answers a query sends a backward frame 7-22 Te
; after the forward frame: a start bit and 8 bits, same coding.
;
; Each TX word sends one forward frame: [15:8] address byte, [7:0] command
; byte. Each forward frame then pushes one RX word:
;   0x0100 | byte   a backward frame was received
;   0x0000          no answer (nothing started within ~29 Te of the last bit)
;   0xFFFF          a broken backward frame: a missing mid-bit edge, or the
;                   bus low after the last bit (several gears answering at
;                   once give this; DALI treats it as "answered").
; The receiver re-locks on every mid-bit edge (it waits for it from 1.5 Te
; after the previous one, for up to 1.3 Te), so a gear's clock may be 10%
; off. After every transaction the bus stays idle for 24 Te before the next
; forward frame (DALI needs at least 22 Te).
;
; One tick = Te / 16: CLKDIV = 1301 at 50 MHz (Te = 416.64 us, -0.01%).
; Pins: DALI bus (through the usual interface: the chip pulls the bus low,
; the receive side reads it) = in_base = out_base = set_base = jmp_pin,
; open drain: PIN_OUT stays 0 and the program drives the direction.
; Config: out_count = 1, set_count = 1, shift left (MSB first) both ways,
; TIMEOUT = 20.
;
; Not done: collision detection while sending (DALI-2 multi-controller
; buses) and the 100 ms "send twice" rule for configuration commands, which
; the host can do by sending the frame twice.
.define LISTEN 18               ; 19 waits of 24 ticks: ~29 Te of listening
.trap trap
.wrap_target
    pull                        ; [15:8] address byte, [7:0] command byte
    set y, 16                   ; 17 bits: the start bit and 16 data bits
    set x, 1                    ; the start bit is a 1
bit:
    mov pindirs, x  [15]        ; first half: low (driven) for a 1
    mov pindirs, ~x [13]        ; second half: the opposite
    out x, 1                    ; the next bit (one too many after the last: harmless)
    jmp y--, bit
    set pindirs, 0              ; t = E, the end of the last bit: release
    mov isr, null
    set y, LISTEN
listen:
    wait 0 pin 0 timeout        ; a backward frame's start bit (or TIMEOUT: trap)
    set y, 8        [6]         ; 9 bits including the start bit
rx:                             ; 0.5 Te after the falling edge / 1.5 Te after a mid-bit edge
    wait any edge 0 timeout     ; the mid-bit edge
    in pins, 1                  ; the level after it is the bit
    nop             [20]
    jmp y--, rx                 ; 1.5 Te after the edge: past any bit-boundary edge
    jmp pin, report             ; stop condition: the bus must be high now
bad:
    mov isr, ~null              ; 0xFFFF: a broken frame
    jmp report
trap:
    mov x, isr                  ; ISR = 0: still waiting for a start bit
    jmp !x, quiet
    jmp bad                     ; a missing mid-bit edge
quiet:
    jmp y--, listen             ; listen again (Y = 0 now: no answer, ISR = 0)
report:
    push
    set y, 31
gap:
    jmp y--, gap    [11]        ; 32 x 12 ticks = 24 Te of idle bus
.wrap
