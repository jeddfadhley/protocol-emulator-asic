.program step
; The PC tracks phase. SET writes (B,A), with A on the low bit.
; From the strobe to the write: flag visibility 1, WAIT 1, dispatch 3.
; Each forward entry NOP balances the extra reverse jump.
; IDLE is valid one tick later. Only WAIT clears STEP.
.define FORWARD 0
.define STEP 1
.define IDLE 2

forward0:
    nop
phase0:
    set pins, 3
    set flag, IDLE
    wait 1 flag STEP
    skip !flag FORWARD
    jmp forward1
    jmp phase3

forward1:
    nop
phase1:
    set pins, 2
    clr flag, IDLE
    wait 1 flag STEP
    skip !flag FORWARD
    jmp forward2
    jmp phase0

forward2:
    nop
phase2:
    set pins, 0
    clr flag, IDLE
    wait 1 flag STEP
    skip !flag FORWARD
    jmp forward3
    jmp phase1

forward3:
    nop
phase3:
    set pins, 1
    clr flag, IDLE
    wait 1 flag STEP
    skip !flag FORWARD
    jmp forward0
    jmp phase2
