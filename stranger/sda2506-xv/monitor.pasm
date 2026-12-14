.program sda2506
.define CLK 8
.define CE 10
; JMP_PIN = CLK, IN_BASE = DATA. Shift right, no autopush.
; Output two words per command: [data:8 C:1 address:7], then opcode.

.wrap_target
    wait 1 gpio CE
next_bit:
    wake pin                ; CLK high also completes the CE# wait
    wait 0 gpio CE
    jmp pin, shift_in       ; CE# falls only with CLK low

    mov x, isr              ; last controller bit (C) is in bit 15
    skip xneg
    jmp read_byte

    mov x, pins             ; DATA at CE# low selects program operation
    in isr, 8               ; rotate D (or zero for erase) above C/address
    set y, 1                ; write
    skip !xodd
    set y, 2                ; erase
    jmp emit

shift_in:
    in pins, 1
    wait 0 gpio CLK
    jmp next_bit

read_byte:
    set y, 7
pulse:
    wait 1 gpio CLK
track_high:
    mov x, pins             ; keep DATA from the end of CLK high
    jmp pin, track_high
    in x, 1                 ; eight bits shift C/address into the low byte
    jmp y--, pulse
    set y, 0                ; read

emit:
    push block
    mov isr, y
    push block
.wrap
