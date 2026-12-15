.program em4305_mod
; EM4305 reader field modulator (engine 0).
; The data line is the 125 kHz carrier itself: high pulses of H = 200 clocks
; (10 ticks at CLKDIV = 19), each followed by a low of H (field on), or a long
; low (field off = a gap).
; One "slot" = 16 carrier pulses. The low after the 16th pulse is
;   10 ticks   (H)    : no gap  -> a "1" bit, or idle carrier
;   400 ticks  (40 H) : 20 fc gap -> ends a "0" bit
;   905 ticks         : 45 fc gap -> first field stop (FFS)
; At the start of every slot it raises flag 3 to ask the encoder (engine 1)
; for this slot's code; the encoder answers with flag 0 (zero) or flag 1
; (FFS) long before the slot ends. No flag = no gap.
.side_set 1
.wrap_target
top:
    set flag, 3        side 1 [9]   ; pulse 1 high: request the slot code
    set y, 13          side 0 [9]
pulses:
    nop                side 1 [9]   ; pulses 2..15
    jmp y--, pulses    side 0 [9]
    nop                side 1 [9]   ; pulse 16
    skip !flag 0       side 0       ; low starts here (1)
    jmp zero           side 0       ; (1)
    skip !flag 1       side 0       ; (1)
    jmp ffs            side 0       ; (1)
    nop                side 0 [5]   ; (6) -> 10 ticks: plain carrier
.wrap
zero:                               ; 2 ticks of low so far
    clr flag, 0        side 0 [11]  ; 12
zgap:
    set x, 23          side 0       ; 1
zl: jmp x--, zl        side 0 [15]  ; 24 * 16 = 384
    jmp top            side 0       ; 1   -> 2 + 12 + 386 = 400
ffs:                                ; 4 ticks of low so far
    clr flag, 1        side 0       ; 1
    set x, 31          side 0       ; 1
fl: jmp x--, fl        side 0 [15]  ; 32 * 16 = 512
    jmp zgap           side 0       ; 1 + 386 -> 905 ticks
