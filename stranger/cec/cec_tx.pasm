.program cec_tx
; HDMI-CEC initiator (sending side), one open-drain line.
;
; One tick = 0.1 ms: CLKDIV = clk / 10 kHz - 1 (99 at 1 MHz, 4999 at 50 MHz).
; The CEC pin is open drain: PIN_OUT stays 0 and side-set drives its
; direction (side 1 = pull low, side 0 = release; the bus pull-up, or the
; pad's released level, makes it high). A follower may pull the line low
; while it is released (the ACK bit); side 0 never fights it.
; Config: side_base = CEC pin, out MSB first (default), X = Y = 0.
;
; Each TX word is one CEC block (byte + EOM + ACK), MSB first:
;   [15]    SOM: 1 = this byte starts a new frame (idle gap + start bit first)
;   [14:7]  the byte, MSB first
;   [6]     EOM
; The ACK bit is always sent as logical 1 (0.6 ms low); the follower
; turns it into 0 by holding the line low to 1.5 ms.
;
; Timing (ticks): start 37 low + 8 high = 4.5 ms; bit 0 = 15 low + 9 high,
; bit 1 = 6 low + 18 high = 2.4 ms. (An EOM bit of 1 has one extra high
; tick, 2.5 ms; the decoder accepts 2.05-2.75 ms.)
.side_set 1 pindirs
.wrap_target
next:
    pull            side 0          ; wait for a block, line released
    out x, 1        side 0          ; x = SOM
    set y, 8        side 0          ; 9 bits in the loop: 8 data + EOM
    jmp !x, bit     side 0
    set x, 7        side 0          ; signal free time: 1 + 8 x 16 = 129 ticks
gap:
    jmp x--, gap    side 0 [15]
    set x, 1        side 1          ; start bit: low 1 ...
st:
    jmp x--, st     side 1 [15]     ; ... + 32 = 33
    nop             side 1 [3]      ; ... + 4 = 37 ticks (3.7 ms)
    nop             side 0 [7]      ; high 8 ticks (0.8 ms)
bit:
    out x, 1        side 1          ; low 1
    jmp !x, zero    side 1 [4]      ; low 6 ticks (0.6 ms)
    nop             side 0 [15]     ; logical 1: high 16 ...
    jmp y--, bit    side 0 [1]      ; ... + 2 = 18 ticks (1.8 ms)
    jmp ack         side 0          ; (last bit only: +1 tick)
zero:
    nop             side 1 [8]      ; logical 0: low 6 + 9 = 15 ticks (1.5 ms)
    nop             side 0 [7]      ; high 8 ...
    jmp y--, bit    side 0          ; ... + 1 = 9 ticks (0.9 ms)
ack:
    nop             side 1 [5]      ; ACK bit sent as 1: low 6 ticks
    nop             side 0 [13]     ; high 14 + pull/out/set/jmp 4 = 18 ticks
.wrap
