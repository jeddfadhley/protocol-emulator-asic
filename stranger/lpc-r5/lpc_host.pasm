; LPC host: one I/O or memory read cycle per message (engine 0, CLKDIV 0).
; Pins: LAD[3:0] = 0..3 (OUT and SET base 0, count 4), LFRAME# = 8, LCLK = 9
; (side-set base 8: side bit 0 = LFRAME#, bit 1 = LCLK).
;   side 1: LFRAME# high, LCLK low    side 3: LFRAME# high, LCLK high
;   side 0: LFRAME# low,  LCLK low    side 2: LFRAME# low,  LCLK high
; One LCLK period = 4 ticks = 4 chip clocks: H1 H2 L1 L2.
; LAD changes only at L2 (the 2nd low clock), LFRAME# only at H2.
; TX FIFO words per message (no autopull; OSR shifts left, MSB nibble first):
;   type (0 = I/O, 1 = memory), then the address: one 16-bit word (I/O) or
;   two (memory: high half, then low half).
; The whole message is fetched while LCLK is stopped low, before START, so a
; slow host never stretches a cycle.
.side_set 2
.wrap_target
    pull block       side 1        ; idle, LCLK low: wait for the type word
    mov x, osr       side 1        ; X = type
    pull block       side 1        ; OSR = address (I/O) or its high half (memory)
    jmp !x, ready    side 1
    mov y, osr       side 1        ; memory: Y = high half
    pull block       side 1        ; OSR = low half
    mov isr, osr     side 1        ; ISR = low half (sent after 4 nibbles)
    mov osr, y       side 1        ; OSR = high half
ready:
    set pins, 0      side 1        ; LAD data 0000 while still released
    nop              side 3        ; H1  an idle clock edge (LFRAME# high, LAD 1111)
    nop              side 2        ; H2  LFRAME# low
    nop              side 0        ; L1
    set pindirs, 15  side 0        ; L2  drive LAD = 0000
    nop              side 2        ; H1  START edge: LFRAME# low, LAD 0000
    jmp !x, io_ct    side 3        ; H2  LFRAME# high from here on
    set y, 7         side 1        ; L1  memory: 8 address nibbles
    set pins, 4      side 1        ; L2  CYCTYPE+DIR = 0100
    set x, 3         side 3 [1]    ; H1 H2  CYCTYPE edge; reload OSR when Y == 3
    jmp a_l2         side 1        ; L1
io_ct:
    set y, 3         side 1        ; L1  I/O: 4 address nibbles
    set pins, 0      side 1        ; L2  CYCTYPE+DIR = 0000
    set x, 31        side 3 [1]    ; H1 H2  CYCTYPE edge; Y never reaches 31: no reload
    jmp a_l2         side 1        ; L1
a_h2:
    skip x!=y        side 3        ; H2
a_l1:
    mov osr, isr     side 1        ; L1  (cancelled unless X == Y: memory, after 4 nibbles)
a_l2:
    out pins, 4      side 1        ; L2  next address nibble
    jmp y--, a_h2    side 3        ; H1  ADDR edge
    nop              side 3        ; H2  (last address nibble)
    nop              side 1        ; L1
    set pins, 15     side 1        ; L2  TAR 1: drive 1111
    nop              side 3 [1]    ; H1 H2  TAR 1 edge
    nop              side 1        ; L1
    set pindirs, 0   side 1        ; L2  release LAD
    set y, 4         side 3 [1]    ; H1 H2  TAR 2 edge
p_loop:
    nop              side 1 [1]    ; L1 L2
    jmp y--, p_loop  side 3 [1]    ; H1 H2  SYNC, DATA, DATA, TAR, TAR edges
.wrap                              ; idle: LCLK stopped low (>= 5 clocks before the next rise)
