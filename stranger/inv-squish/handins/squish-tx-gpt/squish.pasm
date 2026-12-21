.program squish
; TX words: byte count, then one unmodified byte per word.
; ISR = bytes still to load. Y = current symbol length minus 8 units.
; OSR = remaining bits (MSB first). X = temporary or loop counter.
.wrap_target
    pull
    out isr, 16             ; leaves OSR empty for the first byte
    set y, 4                ; reference = 12 units

symbol:
    mov pins, ~pins [18]    ; toggle DATA via loopback, then hold
    mov x, y
hold:
    jmp x--, hold [4]       ; 5 * (Y + 1) clocks

    ; Fold both walls to zero after timing the symbol. Check them
    ; before checking for more data, even on the last bit.
    set x, 8
    skip x!=y
    set y, 0
    jmp !y, snap

    ; Elapsed = 29 + 5*Y (using original Y). All paths take 11 more.
    jmp !osre, buffered
    mov x, isr
    jmp x--, load
    jmp close [7]

load:
    mov isr, x
    pull
    out null, 8             ; discard upper half, leave bits 7..0
bit:
    out x, 1
    jmp y--, add_bit        ; Y was 1..7, so this always decrements
add_bit:
    mov y, y + x
    mov y, y + x            ; net change = 2*bit - 1
    jmp symbol

buffered:
    jmp bit [4]             ; match the five clocks to fetch a byte

snap:
    set y, 4                ; no bit consumed
    jmp symbol [9]

close:
    mov pins, ~pins
    set x, 7
idle:
    jmp x--, idle [31]      ; 8 * 32 clocks without a flip
    push                    ; acknowledge via RX, then wait for a count
.wrap
