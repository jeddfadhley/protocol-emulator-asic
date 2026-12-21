.program tx
; One tick = 5 clocks. SET drives A and B together.
    set pins, 0
    set pindirs, 3
.wrap_target
    wait 1 flag 0
    mov osr, pins
    out x, 8            ; n more bytes after the first, counting the check
    set flag, 1
byte:
    wait 1 flag 0
    mov osr, pins
    set flag, 1
pair:
    set pins, 1 [7]     ; A, 8 ticks
    set pins, 0 [9]
    out y, 2
gap_ab:
    jmp y--, extra_ab   ; 10 + 1 + 1 + 15*symbol ticks
    set pins, 2 [7]     ; B, 8 ticks
    set pins, 0 [4]
    out y, 2
gap_ba:
    jmp y--, extra_ba   ; 5 + 1 + 1 + 15*symbol, then 5 ticks below
    jmp !osre, middle
    jmp x--, byte       ; next byte: wait, mov, set (3 ticks)
    nop [2]             ; final byte: same 3 ticks
    set pins, 1 [7]     ; closing A
    set pins, 0
    set y, 15
idle:
    jmp y--, idle [31]  ; at least 16*32*5 clocks low
    push                ; completion token to host
.wrap

middle:
    jmp pair [3]        ; 4 ticks to match x-- plus the byte handoff
extra_ab:
    jmp gap_ab [13]     ; each extra trip = 14 ticks + 1 for y--
extra_ba:
    jmp gap_ba [13]
