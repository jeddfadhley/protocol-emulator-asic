.program spacing
.trap error
; Engine 1. NRZI on CLK, sample on each change and again 37 clocks
; later if undisturbed. Pin 12 is low for exactly the first 37 samples
; after a change, seen with one clock latency. All offsets are relative
; to the raw synchronized edge t.
    wait 1 gpio 12          ; allow initial idle sample to propagate
start:
    wait 0 gpio 12          ; t+1, no maximum inter-frame gap
    jmp edge

more:
    wait 0 gpio 12 timeout  ; t+39..t+63, TIMEOUT=24
    nop
edge:
    nop [29]                ; t+3..32
    skip flag 0             ; t+33, was this the predicted last edge?
    jmp inside
    clr flag, 0 [2]         ; t+35..37

; Any further edge through t+149 must leave pin 12 low at one
; of these checks. A 37-clock low cannot hide between the checks.
    jmp pin, gap70 [31]     ; t+38
    jmp error
gap70:
    jmp pin, gap102 [31]
    jmp error
gap102:
    jmp pin, gap134 [31]
    jmp error
gap134:
    jmp pin, cutoff [12]
    jmp error
cutoff:
    nop                     ; t+147
    skip !flag 4            ; t+148
    jmp error
    jmp pin, start          ; t+150, next wait starts at t+151
    jmp error

inside:
    nop [2]                 ; t+35..37
    jmp pin, more           ; t+38, check for a full 37 quiet samples
error:
    set flag, 2
    jmp error
