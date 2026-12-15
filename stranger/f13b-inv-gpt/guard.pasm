.program guard
; Engine 2. NRZI on DAT samples on every transition, then after
; 21 quiet clocks. RX_BIT at t+11 is its result through t+10:
; high iff no DAT transition in [t-10,t+10].
again:
    wake flag 4
    wait any edge 0 [10]
    jmp pin, stable
    skip flag 4
    jmp error
stable:
    skip flag 4
    jmp again

; End of capture. The last sample is held.
    in pins, 2
    mov x, isr
    jmp !x, done
error:
    set flag, 3
done:
    jmp done
