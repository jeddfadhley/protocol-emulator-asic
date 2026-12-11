; ARM SWD host (SW-DP, protocol version 1) for Chronium, one engine, CLKDIV 0 (50 MHz).
;
; Pins: SWDIO = pin 0 (uio 0, OUT_BASE, OUT_COUNT 1), SWCLK = pin 8 (side-set, 1 bit).
; Config: OUT_RIGHT, IN_RIGHT, CRC_OUT, CRCPOLY 0x8000 (a 1-bit CRC = running parity
; in CRC[15] of every 1-bit OUT), no autopull/autopush, PULL_THRESH 16.
;
; Host words per message (fields only): op (0 reset, 1 read, 2 write); for read/write
; then APnDP, addr (0/4/8/12); for write then data[15:0], data[31:16].
;
; "bits" clocks X+1 SWCLK cycles and returns with "mov pc, y" (Y = return word, page 0,
; so every return target below is in words 0-31; .define values are checked by handin.py).
; One cycle: fall; +4 clk SWDIO data (OUT from OSR, or held when the OSR is empty);
; +12 clk SWDIO direction = ISR bit 0 (1 drive, 0 release); +28 rise; high 28 clk.
; Enabling: data written with OE off 8 clocks before OE turns on (glitch free).
; Releasing: the data bit out in that cycle is 1 (the line is pulled up), then OE off.

.side_set 1

.define P_TOP  0
.define P_IDLE 4
.define P_RD1  9
.define P_RD2  13
.define P_WR1  16
.define P_WR2  20
.define P_WR3  25
.define P_WR4  29

top:                                ; SWCLK low (stopped) between messages
    pull block          side 0      ; op
    mov x, osr          side 0
    jmp !x, lreset      side 0
    jmp build           side 0
idle:                               ; 8 idle cycles, host drives SWDIO low
    mov osr, null       side 1
    mov isr, ~null      side 1
    set x, 7            side 1
    set y, P_TOP        side 1
    jmp bits            side 1
rd1:                                ; read: edges 9-40 released (turnaround, ACK, data)
    mov isr, null       side 1
    set x, 31           side 1
    set y, P_RD2        side 1
    jmp bits            side 1
rd2:                                ; edges 41-46 released (data, parity, turnaround)
    set x, 5            side 1
    set y, P_IDLE       side 1
    jmp bits            side 1
wr1:                                ; write: edges 9-13 released (turnaround, ACK, turnaround)
    mov isr, null       side 1
    set x, 4            side 1
    set y, P_WR2        side 1
    jmp bits            side 1
wr2:                                ; edges 14-29: data[15:0], host drives again
    pull block          side 1
    mov isr, ~null      side 1
    set x, 15           side 1
    set y, P_WR3        side 1
    jmp bits            side 1
wr3:                                ; edges 30-45: data[31:16]
    pull block          side 1
    set x, 15           side 1
    set y, P_WR4        side 1
    jmp bits            side 1
wr4:                                ; edge 46: even parity of the 32 data bits
    mov osr, ::crc      side 1      ; CRC[15] -> bit 0
    set x, 0            side 1
    set y, P_IDLE       side 1
    jmp bits            side 1

bits:
    skip osre           side 0 [3]  ; falling edge; OSR empty: keep the pin as it is
    out pins, 1         side 0 [7]  ; data, 4 clocks after the fall
    mov pindirs, isr    side 0 [15] ; direction, 12 clocks after the fall
    nop                 side 1 [11] ; rising edge, 28 clocks after the fall
    jmp x--, bits       side 1 [15] ; high 28 clocks
    mov pc, y           side 1

lreset:                             ; line reset: 55 cycles high, then 8 idle
    mov osr, ~null      side 0      ; 16 ones, then the pin holds 1
    mov isr, ~null      side 0
    set x, 27           side 0
    mov x, x + x        side 0      ; 54 -> 55 cycles
    set y, P_IDLE       side 0
    jmp bits            side 0

build:                              ; request in ISR (IN_RIGHT), parity in CRC[15]
    mov crc, null       side 0
    set y, 1            side 0
    in y, 1             side 0      ; Start = 1
    mov osr, x          side 0      ; op
    out y, 1            side 0      ; Y = RnW (op 1 read, 2 write), into the parity
    pull block          side 0      ; APnDP
    out x, 1            side 0
    in x, 1             side 0      ; APnDP
    in y, 1             side 0      ; RnW
    pull block          side 0      ; register byte address
    out null, 2         side 0      ; drop A[1:0] (2-bit OUT: not fed to the CRC)
    out x, 1            side 0
    in x, 1             side 0      ; A[2]
    out x, 1            side 0
    in x, 1             side 0      ; A[3]
    mov osr, ::crc      side 0
    out x, 1            side 0
    in x, 1             side 0      ; Parity
    in null, 1          side 0      ; Stop = 0
    set x, 1            side 0
    in x, 1             side 0      ; Park = 1
    set x, 3            side 0      ; bits 8-15 = 1,1,0,0,0,0,0,0: the released cycles
    in x, 8             side 0      ;  start with a 1, and edges 9-13 feed even parity
    mov osr, isr        side 0
    mov isr, ~null      side 0      ; drive
    set x, 7            side 0      ; 8 request cycles
    jmp !y, wcall       side 0
    set y, P_RD1        side 0
    ljmp bits           side 0
wcall:
    set y, P_WR1        side 0
    ljmp bits           side 0
