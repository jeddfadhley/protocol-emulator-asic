; SWIM host, write on-the-fly (WOTF), low-speed bit format, on engine 0.
; CLKDIV 0: one tick = one chip clock (20 ns at 50 MHz).
; Pin 0 = SWIM line, open drain: PIN_OUT[0] = 0, only the direction moves
; (pindirs 1 = pull low, 0 = release).
; Config: OUT_BASE = SET_BASE = IN_BASE = 0, OUT_COUNT = SET_COUNT = 1,
;         SHIFT: shift left, no autopull, PULL_THRESH 16, CRC_OUT,
;         CRCPOLY 0x8000 (so CRC[15] is the running XOR of the OUT x,1 bits).
; Host words (TX FIFO), per message: N, addr[23:16], addr[15:8], addr[7:0],
; then the N data bytes; one byte per word, in bits 7-0.

; ---------------- entry sequence (once) ----------------
    set x, 24
    in x, 5
    in null, 5              ; ISR = 768: delay-loop count for the half periods
    set pindirs, 1          ; line low ...
    set x, 31
e0: jmp x--, e0 [31]        ; ... 1 + 1 + 32*32 = 1026 clocks (>= 800)
    set y, 3
p1: set pindirs, 0          ; 1 kHz pulse, released half: 1 + 1 + 769*32 = 24610
    mov x, isr
d1: jmp x--, d1 [31]
    set pindirs, 1          ; low half: 1 + 1 + 24608 + 1 = 24611
    mov x, isr
d2: jmp x--, d2 [31]
    jmp y--, p1
    set y, 3
p2: set pindirs, 0          ; 2 kHz pulse, released half: 1 + 1 + 769*16 = 12306
    mov x, isr
d3: jmp x--, d3 [15]
    set pindirs, 1          ; low half: 12307
    mov x, isr
d4: jmp x--, d4 [15]
    jmp y--, p2
    set pindirs, 0 [3]      ; release: the target answers with the sync frame
                            ; [3]: our own low must leave the input synchronizer
                            ; first, or the next wait ends on it
    wait 0 pin 0            ; sync frame starts
    wait 1 pin 0 [15]       ; sync frame over; >= 16 clocks before any frame
    jmp idle

; ---------------- after each frame: what next ----------------
.wrap_target
next:
    skip !flag 0            ; flag 0: the frame just sent was the command
    jmp gotN
    jmp y--, pullf          ; more frames of this message (addr, data)
idle:                       ; wait for a message: its first word is N
    pull block
    mov y, osr              ; keep N for the N frame
    set x, 2                ; command WOTF = 0b010, after a start bit 0:
    mov osr, x              ; OSR = 0x0002, count 0
    out null, 12            ; leaves bits 3..0 = 0 (start), 0, 1, 0
    set flag, 0
    jmp frame
gotN:
    clr flag, 0
    mov osr, y              ; N, count 0
    set x, 3
    mov y, y + x            ; frames after the N frame: 3 address + N data
    out null, 7             ; leaves bit 8 (0 = start bit) and bits 7..0
    jmp frame
pullf:
    pull block
    out null, 7

; ---------------- one frame ----------------
; OSR holds the start bit (0) and the data bits, MSB first, ending at count 16.
; Every bit is 138 clocks: low from t = 0; a 1 releases at t = 13, a 0 at t = 125.
frame:
    mov crc, null
bit:
    out x, 1                ; t = -1 (feeds the parity in CRC[15])
    set pindirs, 1 [12]     ; t = 0: falling edge
    mov pindirs, ~x [31]    ; t = 13: a 1 releases here
    nop [31]
    nop [31]
    nop [15]
    set pindirs, 0 [10]     ; t = 125: release
    jmp !osre, bit          ; t = 136
    mov x, ::crc            ; t = 137: x[0] = even parity of the data bits
    set pindirs, 1 [12]     ; parity bit, t = 0
    mov pindirs, ~x [31]    ; t = 13
    nop [31]
    nop [31]
    nop [15]
    set pindirs, 0 [3]      ; t = 125: release; [3]: let our own low leave the
                            ; 2-flop input synchronizer before waiting
    wait 0 pin 0            ; acknowledge starts
    wait 1 pin 0            ; acknowledge over
    set x, 3
ad: jmp x--, ad [31]        ; 129 more clocks (+ dispatch): >= 131 after the ack's fall
.wrap                       ; back to next (wrapping costs no clock)
