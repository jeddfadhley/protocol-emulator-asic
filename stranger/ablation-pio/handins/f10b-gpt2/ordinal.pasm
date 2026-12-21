.program ordinal
.side_set 3
; OUT PC takes the top three bits of the nibble. The first mask is on
; pins 4..6. The target names the unordered pair of wires toggled first.
    jmp pair01 side 1 [1]
    jmp pair02 side 1 [1]
    jmp pair03 side 1 [1]
    jmp pair01 side 2 [1]
    jmp pair12 side 2 [1]
    jmp pair13 side 2 [1]
    jmp pair02 side 4 [1]
    jmp pair12 side 4 [1]

; SET and SIDE together give (third_even << 4) | second on pins 4..11.
; Next SIDE gives third_odd without its always-set high bit.
pair01:
    set pins, 14 side 3 [2]
    jmp select side 3 [1]
pair02:
    set pins, 14 side 5 [2]
    jmp select side 5 [1]
pair03:
    set pins, 23 side 1 [2]
    jmp select side 5 [1]
pair12:
    set pins, 14 side 6 [2]
    jmp select side 6 [1]
pair13:
    set pins, 23 side 2 [2]
    jmp select side 6 [1]
select:
    jmp !y, idle side 0     ; reset enters at word 0, bypass dummy result
    out pins, 1 side 0      ; low bit selects third mask via pin 7
    wait 1 flag 1 side 0
    jmp x--, data side 0
idle:
    set pins, 31 side 7     ; pin 7 high marks EOF on the final request
    pull side 7
    out isr, 8 side 7       ; n = tag and data byte count, tag still in OSR
    set y, 1 side 7
    in y, 1 side 7          ; 2*n+1 more nibbles after the first, incl. check
    mov x, isr side 7
    set flag, 2 side 7
    wait 1 flag 1 side 0 [1]
data:
    set pins, 0 side 0
    out pc, 3 side 0
