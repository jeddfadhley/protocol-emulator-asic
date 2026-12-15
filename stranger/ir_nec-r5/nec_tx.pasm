; NEC IR transmitter (standard 8-bit address), engine 0.
;
; Configuration (handin.py): CLKDIV 187, so one tick = 188 clocks = 3.76 us
; at 50 MHz. SET_BASE 8, SET_COUNT 1 (LED = pin 8 = uo_out[0]).
; SHIFT: OUT_RIGHT (LSB first), PULL_THRESH 16, no autopull/autopush.
;
; Carrier: 7 ticks = 1316 clocks = 37.994 kHz, high 2 ticks (duty 2/7).
; Marks: 9 ms = 342 periods (2394 ticks), 562.5 us = 21 periods (147 ticks).
; Segment = ticks from one mark's last rising edge to the next rising edge;
; space = segment - 7.
;   header space 1197 ticks (4.501 ms), bit 0 space 152 (0.572 ms, bit 1.124 ms),
;   bit 1 space 451 (1.696 ms, bit 2.248 ms), repeat space 598 (2.248 ms).
;   frame/repeat cycle: start to next repeat start 28706 / 28732 ticks
;   (107.94 / 108.03 ms).
;
; Host words per message: address, command, repeats (fields as given).
; After the last mark of a frame or repeat code, the remaining repeat count
; is pushed to the RX FIFO (0 = this message is completely on the wire).
;
; Registers: OSR = bits being sent, ISR = the next 16 bits (command pair),
; CRC (V) = repeats left, X/Y = loop counters, flag 0 = second half of the
; 32 bits, flag 1 = repeat code (not frame).

.program nec_tx
.wrap_target
idle:
    pull block              ; address a
    mov y, ~osr
    in y, 8
    in osr, 8               ; ISR = ~a << 8 | a
    pull block              ; command c
    mov y, ~osr
    mov x, osr
    pull block              ; repeats r
    mov crc, osr            ; V = r
    mov osr, isr            ; OSR = address pair (16 bits to send)
    in y, 8
    in x, 8                 ; ISR = ~c << 8 | c
    clr flag, 0
    clr flag, 1
hdr:                        ; 9 ms mark: 18 x 19 carrier periods of 7 ticks
    set y, 17
hmo:
    set x, 18
hmi:
    set pins, 1 [1]         ; 2 ticks on
    set pins, 0 [1]         ; off: 2 + 1 + 2 (hmj) or 2 + 1 + 1 + 1 (set x)
    jmp x--, hmj
    jmp y--, hmo
    skip !flag 1            ; frame: cancel the jump
    jmp rsp
    set y, 31               ; header space: 2 + 1 + 1024 + 10 + 160 + 1 = 1198 after exit
hs1:
    jmp y--, hs1 [31]
    set y, 4 [9]
hs2:
    jmp y--, hs2 [31]
bit:
    set x, 20               ; 21 carrier periods
tm:
    set pins, 1 [1]
    set pins, 0 [3]
    jmp x--, tm
    out x, 1                ; space: 1 + 15 + 128 + 1 (+ 11 + 288 for a 1) + 7
    set y, 3 [14]
b0:
    jmp y--, b0 [31]
    jmp !x, tail
    set y, 8 [10]
b1:
    jmp y--, b1 [31]
tail:                       ; every way out takes 7 ticks to the next rising edge
    jmp !osre, bpre         ; more bits: 1 + 5 + 1
    skip !flag 0            ; 32 bits sent: 1 + 1 + 1 + 4
    jmp stop
    set flag, 0             ; 16 bits sent: 1 + 1 + 1 + 1 + 1 + 1 + 1
    mov osr, isr
    jmp bit
bpre:
    jmp bit [4]
hmj:
    jmp hmi [1]
rsp:                        ; repeat space: 2 + 17 + 576 + 4 = 599 after exit
    set y, 17 [16]
rl:
    jmp y--, rl [31]
stop:                       ; final 562.5 us mark (frame and repeat code)
    set x, 20 [3]
sm:
    set pins, 1 [1]
    set pins, 0 [3]
    jmp x--, sm
    mov isr, crc            ; tell the host how many repeats are left
    push noblock
    set x, 11               ; pad after a frame: 12 x 881
    skip !flag 1
    set x, 28 [31]          ; pad after a repeat code: 29 x 881
pad:
    set y, 26
pl:
    jmp y--, pl [31]
    jmp x--, pad [15]
    mov x, crc
    jmp !x, idle            ; no repeats left: next message
    jmp x--, dec
dec:
    mov crc, x
    set flag, 1
    jmp hdr
.wrap
