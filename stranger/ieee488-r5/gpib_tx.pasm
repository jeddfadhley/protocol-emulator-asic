; IEEE 488.1 (GPIB) controller-talker: source handshake (SH), ATN, END.
; One engine, CLKDIV 0 (one tick = one clock = 20 ns at 50 MHz).
;
; Pins (all negative logic, low = true):
;   in : 0 NRFD, 1 NDAC (listeners; never driven here)
;   side-set (1 bit, base 2): DAV
;   set  (2 bits, base 3):    bit 0 = EOI level, bit 1 = ATN level
;   mov pins (8 bits, base 5): DIO1..DIO8 (pins 5-12), written as ~byte
;
; Host words per message (TX FIFO), the message's own fields:
;   header: [3:0] len(cmd), [10:4] len(data), [11] end
;   then each cmd byte, then each data byte, one word each (byte in [7:0]).
; SHIFT.OUT_RIGHT is set (the header is unpacked from bit 0 up).
;
; Every byte: put DIO (and ATN/EOI) on the lines, wait T1 (110 clocks from
; the last line change to DAV true), wait for NRFD false, DAV true, wait for
; NDAC false, DAV false. Lines change again only on a later instruction.

.program gpib_tx
.side_set 1

.wrap_target
msg:
    pull block          side 1      ; header
    out x, 4            side 1      ; X = number of cmd bytes
    out y, 7            side 1      ; Y = number of data bytes
    mov isr, osr        side 1      ; ISR bit 0 = end
    jmp !x, data        side 1
    set pins, 0b01      side 1      ; ATN true, EOI false
cloop:
    pull block          side 1      ; cmd byte
    mov pins, ~osr      side 1      ; DIO1..8 <- byte (true = low)
    nop                 side 1 [15] ; T1: 6 x 16 + 12 + 1 + 1 = 110 clocks
    nop                 side 1 [15]
    nop                 side 1 [15]
    nop                 side 1 [15]
    nop                 side 1 [15]
    nop                 side 1 [15]
    nop                 side 1 [11]
    wait 1 gpio 0       side 1      ; NRFD false: all listeners ready
    wait 1 gpio 1       side 0      ; DAV true, until NDAC false (accepted)
    jmp x--, cnext      side 1      ; DAV false; X -= 1
cnext:
    jmp !x, data        side 1
    jmp cloop           side 1
data:
    set pins, 0b11      side 1      ; ATN false, EOI false
    mov x, isr          side 1      ; X = end (0 or 1)
    jmp !y, done        side 1
dloop:                              ; Y = data bytes left, this one included
    pull block          side 1      ; data byte
    mov pins, ~osr      side 1      ; DIO1..8 <- byte
    skip x!=y           side 1      ; last byte (Y == 1) and end (X == 1):
    set pins, 0b10      side 1      ;   EOI true (ATN stays false)
    nop                 side 1 [15] ; T1: 6 x 16 + 12 + 1 + 1 = 110 clocks
    nop                 side 1 [15]
    nop                 side 1 [15]
    nop                 side 1 [15]
    nop                 side 1 [15]
    nop                 side 1 [15]
    nop                 side 1 [11]
    wait 1 gpio 0       side 1      ; NRFD false
    wait 1 gpio 1       side 0      ; DAV true, until NDAC false
    jmp y--, dnext      side 1      ; DAV false; Y -= 1
dnext:
    jmp !y, done        side 1
    jmp dloop           side 1
done:
    set pins, 0b11      side 1      ; idle: ATN false, EOI false
.wrap
