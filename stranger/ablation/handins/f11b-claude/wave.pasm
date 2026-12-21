; Engine 1: the edges. 1 tick = 1 clock = 20 ns, U = 100 ticks.
; OUT and SET pins: bit 0 = A, bit 1 = B. Flags 3-7: see grouper.pasm.
; OSR = level of both wires before the cell (all ones or 0).
.program wave
idle:
    wait 1 flag 7
    mov osr, ~null
    set pins, 0b10   [31]   ; t = 0: A falls          (32 + 16 + 11 x 32 = 400)
    set x, 10        [15]
a1: jmp x--, a1      [31]
    set pins, 0b00   [31]   ; 4U: B falls
    set x, 10        [15]
a2: jmp x--, a2      [31]
    set pins, 0b01   [31]   ; 8U: A rises
    set x, 10        [15]
a3: jmp x--, a3      [31]
    set pins, 0b11   [31]   ; 12U: B rises; 32 + 5 + 17 x 32 = 581 = 6U - 19
    set x, 16        [4]
a4: jmp x--, a4      [31]
.wrap_target
cell:                       ; 19 ticks before the lead edge
    wait 1 flag 3           ; never stalls inside a message
    skip !flag 7
    jmp over
    set x, 1
    set y, 0                ; ISR = 4 - L
    skip flag 5
    set y, 2
    skip flag 6
    mov y, y + x
    mov isr, y
    set y, 0                ; Y = L - 1
    skip !flag 5
    set y, 2
    skip !flag 6
    mov y, y + x
    set x, 2                ; level + 2 toggles B; its complement toggles A
    mov x, x + osr
    skip flag 4
    mov x, ~x
    mov pins, x      [30]   ; lead edge
    jmp l2
l1: nop              [31]   ; loop: 100 ticks
l2: nop              [31]
    nop              [3]
    jmp y--, l1      [31]
    mov pins, ~osr          ; lag edge, L * 100 ticks after the lead
    mov osr, ~osr
    mov y, isr
    jmp g2
g1: nop              [31]   ; loop: (4 - L) * 100 ticks
    nop              [31]
    nop              [3]
g2: jmp y--, g1      [31]
    nop              [31]   ; 145 ticks; 200 + (4 - L) * 100 from lag to lead
    nop              [31]
    nop              [31]
    nop              [31]
    nop              [16]
.wrap
over:
    clr flag, 7
    set x, 31
o1: nop              [31]   ; both wires stay high for 2048 ticks more
    jmp x--, o1      [31]
    jmp idle
