; HDMI-CEC initiator (transmitter), one open-drain pin.
;
; Tick = 0.1 ms (CLKDIV = 4999 at 50 MHz). The line is pulled low with
; `set pindirs, 1` (PIN_OUT stays 0) and released with `set pindirs, 0`.
; SET_BASE = IN_BASE = the CEC pin, SET_COUNT = 1. OSR shifts MSB first.
;
; One TX word per byte:  bit 15 = SOF (send bus-free time + start bit first),
;                        bits 14..7 = data byte (MSB first), bit 6 = EOM.
; Timing (ticks): start bit 37 low / 45 total; bit 0 = 15 low, bit 1 = 6 low,
; 24 total. The ACK slot is sent as a 1 and the line is sampled at 1.0 ms
; (a follower that acknowledges holds it low until 1.5 ms). The sampled ACK
; bits of a frame (one per byte, first byte highest) are pushed to the RX FIFO
; after the EOM byte.
.program cec_tx
.wrap_target
next:
    pull block
    out x, 1                ; SOF flag
    jmp !x, bits
    set x, 20
free:
    jmp x--, free [7]       ; 21 * 8 = 168 ticks = 7 bit periods of bus-free time
    set pindirs, 1 [31]     ; start bit: low ...
    nop [4]                 ; ... 32 + 5 = 37 ticks (3.7 ms)
    set pindirs, 0 [5]      ; high 6 + set y + out = 8 ticks -> 4.5 ms total
bits:
    set y, 8                ; 8 data bits + EOM
bitloop:
    out x, 1
    set pindirs, 1 [4]      ; falling edge, t = 0
    jmp !x, zero            ; t = 5
    set pindirs, 0 [15]     ; '1': released at t = 6 (0.6 ms low)
    jmp y--, bitloop        ; t = 22, next fall at 24
    jmp ack                 ; t = 23
zero:
    nop [8]                 ; t = 6..14
    set pindirs, 0 [6]      ; '0': released at t = 15 (1.5 ms low)
    jmp y--, bitloop        ; t = 22, next fall at 24
    nop                     ; t = 23
ack:
    set pindirs, 1 [5]      ; ACK slot sent as '1': 6 ticks low
    set pindirs, 0 [3]      ; t = 6..9
    in pins, 1              ; t = 10: sample (0 = a follower holds it low)
    skip !xodd              ; X still holds the EOM bit
    push noblock [6]        ; frame done: report its ACK bits
.wrap                       ; pull, out, jmp, set y, out -> next fall at t = 24
