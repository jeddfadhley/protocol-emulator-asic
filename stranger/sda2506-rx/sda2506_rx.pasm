; SDA 2506-5 bus monitor (listen only), engine 0, CLKDIV 0 (50 MHz).
; IN_BASE = 9: pin 0 = DATA (ui_in[1]), pin 1 = CE# (ui_in[2]),
;              pin 15 = CLK (ui_in[0]); in a PINS snapshot bit 0 = DATA,
;              bit 1 = CE#, bit 15 = CLK.
; JMP_PIN = 10 (CE#). SHIFT: IN_RIGHT, no autopush, PULL_THRESH = 8.
; Every command gives two RX words (to the packet RAM by RX DMA):
;   word 1 = the shift-in bits, right-shifted: bit 15 = C (last bit),
;            bits 8-14 = A0..A6, bits 0-7 = D0..D7 for a write (0 otherwise)
;   word 2 = read (C=0): bits 8-15 = D0..D7 the memory put out
;            program (C=1): the PINS snapshot ~0.6 us after CE# fell,
;            bit 0 = DATA (0 write, 1 erase), bit 1 = CE# (0)
.program sda2506_rx
start:
    wait 1 pin 1            ; CE# high: shift-in phase
    wait 0 pin 15           ; CLK low
shift:
    wake !pin               ; ... or CE# falls (execute)
    wait 1 pin 15           ; CLK rising edge
    jmp pin, bit            ; CE# still high: a data bit
    jmp exec                ; CE# fell
bit:
    mov x, pins             ; X bit 0 = DATA at the rising edge
    in x, 1                 ; into ISR bit 15 (older bits move down)
    wait 0 pin 15           ; CLK falls
    jmp shift
exec:                       ; CE# low, CLK low; X bit 0 = C, the last bit
    skip xodd
    jmp read
    push [31]               ; program: word 1, then let DATA settle
    nop [31]
    in pins, 16             ; DATA at bit 0 selects write (0) / erase (1)
    push
    jmp start               ; wait for CE# to rise
read:
    push                    ; word 1
    mov osr, null           ; OSR count 0: counts the 8 data bits
rd_bit:
    wait 1 pin 15           ; CLK rises; memory drives the bit
rd_hi:
    mov y, x                ; Y = the last snapshot taken with CLK high
    mov x, pins
    skip !xneg              ; CLK (bit 15) went low: leave the loop
    jmp rd_hi
    in y, 1                 ; DATA just before the falling edge
    out null, 1
    jmp !osre, rd_bit
    push                    ; word 2: D0..D7 in bits 8-15
.wrap
