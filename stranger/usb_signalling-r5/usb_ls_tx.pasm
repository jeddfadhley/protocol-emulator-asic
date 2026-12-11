; USB low-speed packet transmitter (engine 0, CLKDIV 0).
; Pins: OUT_BASE = SET_BASE = 8, OUT_COUNT = SET_COUNT = 2
;   pin 8 = D+, pin 9 = D-;  J = 2 (D+ 0, D- 1), K = 1, SE0 = 0.
; SHIFT: OUT_RIGHT (LSB first), AUTOPULL, PULL_THRESH 8, CRC_OUT; CRCPOLY 0x8005.
; Input words (TX FIFO, fed by DMA): pid (4-bit code), then one word per data byte.
;
; Every bit cell starts at "wait 1 flag 0" (engine 1's bit clock) followed by
; one pin write, so all edges have the same latency from the clock.
; Registers:  ISR = line level of the next cell (bits 1:0: 2 = J, 1 = K;
;             NRZI toggles it with mov isr, ~isr),
;             Y = ones still allowed before a stuff bit (0 -> stuff next),
;             X = current bit, OSR = bits of the current byte.
; Flags: 0 bit clock, 1 DATA packet (CRC follows), 2 PID phase (CRC not yet
;        preset), 4 first CRC byte in OSR, 3 second CRC byte in OSR.

.program usb_ls_tx
.wrap_target
start:
    set pins, 2                 ; J (idle)
    wait 1 flag 0
    wait 1 flag 0
    wait 1 flag 0
idle:
    pull block                  ; header: the PID code          (host polls for this PC)
    mov x, osr                  ; X = pid
    mov y, ~x
    in y, 4                     ; ISR = ~pid nibble
    in x, 4                     ; ISR low byte = ~pid<<4 | pid  (the PID byte)
    mov osr, isr                ; OSR count 0; the low 8 bits are sent
    clr flag, 1
    skip !xodd                  ; DATA0/DATA1 (and DATA2/MDATA) have PID bit 0 = 1
    set flag, 1
    set flag, 2
    clr flag, 3
    clr flag, 4
    set x, 1
    mov isr, x                  ; after SYNC the line is K
    set y, 5                    ; the SYNC's last 1 counts toward stuffing
    set x, 2                    ; 3 x KJ
    wait 1 flag 0               ; drop a stale clock flag; align to the clock
    ; SYNC KJKJKJK, its 8th cell (K) is the first cell of the loop
sync:
    wait 1 flag 0
    set pins, 1
    wait 1 flag 0
    set pins, 2
    jmp x--, sync
    wait 1 flag 0
    set pins, 1
cell:
    wait 1 flag 0
    mov pins, isr               ; drive this cell
    jmp !y, toggle              ; six 1s sent: the next cell is a stuff 0
    jmp !osre, getbit           ; bits left in this byte
    skip !txdata                ; byte boundary: more data bytes?
    jmp more
    skip flag 1                 ; no more bytes: handshake -> EOP
    jmp eop
    skip !flag 3                ; second CRC byte done -> EOP
    jmp eop
    skip !flag 4                ; first CRC byte done -> second
    jmp crc2
    skip !flag 2                ; zero-length DATA: CRC of nothing
    mov crc, ~null
    mov x, ~crc                 ; ones' complement of the remainder,
    mov osr, ::x                ; highest-order bit first
    set flag, 4
    jmp getbit
crc2:
    mov osr, osr                ; count back to 0: the next 8 bits are CRC bits 7..0
    clr flag, 4
    set flag, 3
    jmp getbit
more:
    skip !flag 2                ; first data byte: preset the CRC to all ones
    mov crc, ~null
    clr flag, 2
getbit:
    out x, 1                    ; (autopull of the next byte; CRC fed)
    jmp !x, toggle
    jmp y--, cell               ; a 1: keep the level, one fewer 1 allowed
toggle:                         ; a 0 (data or stuff): NRZI toggle
    mov isr, ~isr
    set y, 6
    jmp cell
eop:
    wait 1 flag 0
    set pins, 0                 ; SE0, two bit times
    wait 1 flag 0
    wait 1 flag 0
    set pins, 2                 ; J (start drives J again and waits 3 cells)
.wrap
