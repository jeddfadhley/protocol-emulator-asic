; Engine 0. FIFO words are N followed by N bytes, all right justified.
; Y counts bytes still to pull. X counts down within each three-bit cell.
.program feed
.wrap_target
    pull
    mov y, osr
    out null, 12            ; only the low nibble of N goes on the wire
    set pins, 0             ; clear both EOF (13) and check phase (14)
    set flag, 1             ; start the announce while preparing cell 0
    jmp group
byte:
    pull
    out null, 8
bit:
    out pins, 1             ; serial bit on 10, also consumed by engine 1
    in pins, 1              ; append it to the low three bits of ISR
    set flag, 0 [23]        ; allow CRC update before sampling or changing data
    jmp !osre, count
    jmp pin, last           ; check exhausted, finish cell with shifted zeros
count:
    jmp x--, more
    mov pins, isr           ; publish cell on 12:10 until engine 2 takes it
    wait 1 flag 2
group:
    set x, 2
more:
    jmp !osre, bit
    jmp y--, byte

    ; Freeze the eight CRC bits, clearing unrelated bits for zero padding.
    ; Rotation by IN_BASE 10 puts pins 9:2 at the top of the word.
    set pins, 2
    mov osr, pins
    out y, 8
    mov osr, y
    out null, 8
    jmp bit
last:
    jmp x--, bit
    mov pins, isr
    set pins, 1             ; EOF persists through the end of the pair
    wait 1 flag 2
    mov pins, null          ; supply zero if the pair needs another cell
    wait 1 flag 3           ; pair complete, both wires high again
    clr flag, 2             ; discard any acknowledgement of the extra cell
.wrap
