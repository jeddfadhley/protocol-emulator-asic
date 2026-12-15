; SDA 2506-5 erase/write controller. Engine 0, CLKDIV 49: 1 tick = 1 us at 50 MHz.
; Pins: side-set -> CLK (8), OUT (1 bit) -> DATA (9), SET (1 bit) -> CE (10).
; OSR shifts right (LSB first). Host FIFO words per message:
;   op (0 = write, 1 = erase), then for a write the data byte, then the address.
; Bit cell (10 ticks = 10 us, 100 kHz): DATA changes, 3 us setup, CLK high 5 us,
; CLK low 2 us + 3 us = 5 us low. Hold after the rising edge: 5 us.
.program sda2506
.side_set 1
.wrap_target
start:
    pull block          side 0          ; op
    mov y, osr          side 0          ; Y = 0 write, 1 erase
    jmp !y, wr          side 0
    jmp ad              side 0          ; erase: no data byte
wr:
    pull block          side 0          ; data byte
    set x, 7            side 0
dl:
    out pins, 1         side 0 [2]      ; D0..D7
    nop                 side 1 [4]      ; CLK high 5 us
    jmp x--, dl         side 0 [1]
ad:
    pull block          side 0          ; address
    set x, 6            side 0
al:
    out pins, 1         side 0 [2]      ; A0..A6
    nop                 side 1 [4]
    jmp x--, al         side 0 [1]
    mov pins, ~null     side 0 [2]      ; control bit = 1
    nop                 side 1 [4]
    nop                 side 0 [4]      ; CLK low; 7 us after the last fall so far
    mov pins, y         side 0 [4]      ; mode select: DATA = 0 write, 1 erase; 5 us setup
    set x, 19           side 0          ; 12 us from the last CLK fall to CE fall
    set pins, 0         side 0 [15]     ; CE low: programming starts
outer:
    set y, 31           side 0 [5]      ; 6
inner:
    jmp y--, inner      side 0 [15]     ; 32 x 16 = 512
    jmp x--, outer      side 0 [6]      ; 7  -> 525 per pass, 20 passes = 10500 us
    set pins, 1         side 0 [7]      ; CE high; >= 8 us before any next CLK rise
.wrap
