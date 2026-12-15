.program microwire
; IN_BASE = DI (10), JMP_PIN = CS (8), left shift, manual pushes.
.define CS 8
.define SK 9

    set y, 1                ; prefix keeps leading zeros in each chunk
.wrap_target
select:
    wait 1 gpio CS
    wake !pin
    wait 1 gpio SK          ; first rise is the start bit
    skip pin
    jmp select              ; CS fell without clocks (status poll)

chunk:
    mov isr, y
    set x, 14               ; up to 15 bits after the prefix
next_bit:
    wait 0 gpio SK          ; finish the preceding high phase
    wake !pin
    wait 1 gpio SK
    jmp pin, sample
    push block              ; CS fell: final chunk, even if just the prefix
.wrap

sample:
    in pins, 1
    jmp x--, next_bit
    push block              ; 15 bits, prefix now at bit 15: more follows
    jmp chunk
