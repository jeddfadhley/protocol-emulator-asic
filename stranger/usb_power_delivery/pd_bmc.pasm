.program pd_bmc
; USB PD line driver, engine 0: preamble + Biphase Mark Coding (BMC).
; Engine 1 (pd_sym.pasm) posts one 5-bit 4b5b symbol at a time on pins
; 9..13 and raises flag 0; this engine latches it (flag 0 auto-clears) and
; plays its 5 bits out LSB first on the CC pin (pin 8).
;   flag 1 = start of packet (send the preamble)
;   flag 0 = a symbol is on pins 9..13
;   flag 2 = the EOP symbol was latched: finish the packet after it
; Needs CTRL.LOOPBACK (the engine reads its own CC level and engine 1's
; symbol pins). Config: CLKDIV 3 (80 ns tick), out_base = in_base = 8,
; out_count 1, out_right, pull_thresh 6.
; One bit = 40 ticks = 3.2 us (312.5 kbit/s); a 1 has a mid-bit transition
; at 20 ticks.
.wrap_target
idle:
    wait 1 flag 1               ; a packet is coming
    set y, 31                   ; 32 x (0,1) = 64-bit preamble
pre:
    mov pins, ~pins     [19]    ; bit 0: transition, 40 ticks
    nop                 [19]
    mov pins, ~pins     [19]    ; bit 1: transition, 20 ticks
    mov pins, ~pins     [18]    ; mid-bit transition, 19 + 1
    jmp y--, pre
sym:
    wait 1 flag 0               ; next symbol posted (clears flag 0)
    mov osr, pins               ; bit 0 = CC level, bits 1..5 = symbol
    out null, 1                 ; drop the CC level (OSR count 1)
bit:
    mov pins, ~pins     [17]    ; transition at every bit start
    out x, 1
    skip !xodd                  ; a 0 cancels the mid-bit transition
    mov pins, ~pins     [9]     ; (same ticks either way)
    jmp !osre, bit      [9]     ; 5 bits (count 1 -> 6)
    skip flag 2                 ; EOP sent?
    jmp sym
    wait 1 flag 2               ; clear it
    mov pins, ~pins             ; closing transition of the last bit
    set x, 31
gap:
    jmp x--, gap        [31]    ; 1024 ticks = 82 us inter-frame gap
.wrap
