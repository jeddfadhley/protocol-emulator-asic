; Z80 CPU bus master: one machine cycle per host word.
;
; Pins:  SET base 0, count 5:  bit0 /M1, bit1 /RD, bit2 /WR, bit3 /MREQ, bit4 /IORQ
;        OUT base 7, 8 bits:   D0-D7 on pins 7-14
; Host word (OUT_RIGHT, LSB first): [7:0] data byte, [10:8] cycle kind
;        2 = opcode fetch (M1), 3 = memory read, 4 = memory write,
;        5 = I/O read, 6 = I/O write
; Autopull with PULL_THRESH = 11: each word is 8 + 3 bits.
; CLKDIV = 5: a tick is 6 clocks (120 ns); a T-state is two ticks (~4.2 MHz Z80).
; Idle (TX FIFO empty): stalls in `out pins, 8` with every strobe high.

.program z80_bus
start:
    out pins, 8             ; data byte onto D0-D7
    out pc, 3               ; dispatch on the cycle kind (2..6)
    jmp fetch               ; 2
    jmp memrd               ; 3
    jmp memwr               ; 4
    jmp iord                ; 5
    jmp iowr                ; 6

fetch:                      ; M1 cycle: T1-T2 read, T3-T4 refresh
    set pins, 0b11110 [1]   ; T1: /M1 low
    set pins, 0b10100 [3]   ; /MREQ, /RD low (with /M1): opcode read
    set pins, 0b11111       ; T3: /M1, /MREQ, /RD high
    set pins, 0b10111 [2]   ; refresh: /MREQ low alone
    set pins, 0b11111
    jmp start

memrd:                      ; T1-T3
    set pins, 0b10101 [4]   ; /MREQ, /RD low
    set pins, 0b11111
    jmp start

memwr:                      ; T1-T3: /MREQ first, then /WR
    set pins, 0b10111 [1]   ; /MREQ low, data already valid
    set pins, 0b10011 [2]   ; /WR low
    set pins, 0b11111
    jmp start

iord:                       ; T1-T3 plus the automatic wait state
    set pins, 0b01101 [5]   ; /IORQ, /RD low
    set pins, 0b11111
    jmp start

iowr:
    set pins, 0b01011 [5]   ; /IORQ, /WR low
    set pins, 0b11111
    jmp start
