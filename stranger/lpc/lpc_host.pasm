; LPC host (controller): I/O read and memory read cycles.
;
; Pins: LAD[3:0] = pins 0-3 (OUT_BASE = SET_BASE = IN_BASE = 0),
;       LFRAME#  = pin 4 (SET_COUNT = 5 covers LAD + LFRAME#),
;       LCLK     = pin 5 (side-set, SIDE_BASE = 5).
; One LCLK period = 8 ticks: 4 low (all LAD/LFRAME# changes happen here),
; 4 high (rising edge at the start of the high phase).
;
; Host feeds per cycle (TX FIFO, autopull at 16):
;   word 0: [15:12] CT/DR nibble, [11:0] number of address nibbles - 1
;   then the address, MSB first: 1 word (I/O, 4 nibbles) or 2 words
;   (memory, 8 nibbles: high word first).
; The engine pushes the data byte the target returned (RX FIFO, [7:0]).
; Shift config: OUT left (MSB first), IN right, autopull thresh 16.
.side_set 1
.wrap_target
    pull block           side 1 [3]  ; idle clock high; wait for a cycle
    set pins, 0b00000    side 0 [3]  ; LFRAME# low, LAD = START 0000
    nop                  side 1 [3]
    set pins, 0b10000    side 0 [3]  ; LFRAME# high, START still on LAD
    nop                  side 1 [3]  ;   (the decoder takes START here)
    out pins, 4          side 0 [3]  ; CT/DR
    out x, 12            side 1 [3]  ; X = address nibbles - 1
addr:
    out pins, 4          side 0 [3]  ; address nibble, MSN first
    jmp x--, addr        side 1 [3]
    set pins, 0b11111    side 0 [3]  ; TAR 1: host drives 1111
    nop                  side 1 [3]
    set pindirs, 0b10000 side 0 [3]  ; TAR 2: host releases LAD (pull-ups)
    nop                  side 1 [3]
    nop                  side 0 [3]  ; SYNC (target drives)
    nop                  side 1 [3]
    nop                  side 0 [3]  ; DATA low nibble (target)
    in pins, 4           side 1 [3]  ; sample on the rising edge
    nop                  side 0 [3]  ; DATA high nibble (target)
    in pins, 4           side 1 [3]
    nop                  side 0 [3]  ; TAR 1 (target drives 1111)
    in null, 8           side 1 [3]  ; ISR[7:0] = data byte
    push block           side 0 [3]  ; TAR 2 (target releases)
    nop                  side 1 [3]
    set pindirs, 0b11111 side 0 [3]  ; host drives the idle 1111 again
.wrap
