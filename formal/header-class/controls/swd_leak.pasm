.program swd_leak
; Failing control, wrong on purpose: swd.pasm with one payload bit that adds a tick.
; The header take (word 0) is where swd.pasm has it.
.side_set 1
.wrap_target
cmd:
    pull                side 0
    out x, 6            side 0      ; x = n - 1
    out y, 1            side 0      ; y = read
    out null, 9         side 0      ; the rest of the word: the next OUT autopulls
    jmp !y, write       side 0
    set pindirs, 0      side 0 [2]  ; release SWDIO
read_bit:
    in pins, 1          side 1 [1]  ; rising edge: sample the bit the target set a period ago
    jmp x--, read_bit   side 0 [1]
    push                side 0 [1]  ; the last, partial word
    jmp cmd             side 0 [1]
write:
    set pindirs, 1      side 0 [2]
write_bit:
    out pins, 1         side 0 [1]  ; SWDIO changes while SWCLK is low
    out y, 1            side 0      ; leak: one more payload bit
    jmp !y, even        side 0
    nop                 side 0
even:
    jmp x--, write_bit  side 1 [1]  ; the target samples on the rising edge
.wrap
