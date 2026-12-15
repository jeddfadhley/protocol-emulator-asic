; FlexRay A, 50 MHz, IN_BASE 8, shift left, autopush at 16 bits.
; Tick 0 in each byte is the falling edge in its BSS.
.program flexray_rx
.wrap_target
    wait 0 pin 0              ; TSS
    set y, 1
    wait 1 pin 0              ; FSS runs into first BSS high

; Word 0 is header bytes 1 and 2, including the reserved bit.
header:
    wait 0 edge 0 [5]
    set x, 7
header_bit:
    in pins, 1 [3]            ; ticks 7, 12, ..., 42
    jmp x--, header_bit
    jmp y--, header           ; tick 47, next wait arms at 48

; Word 1 is 000, length in words (7), cycle (6). Leave the
; length in the ISR across the 11 header CRC bits.
    wait 0 edge 0 [4]
    in null, 3
    set x, 6
length_bit:
    in pins, 1 [3]
    jmp x--, length_bit
    mov y, isr                ; tick 42 of byte 3
    mov y, y + y [4]          ; payload bytes

    wait 0 edge 0 [31]        ; byte 4 is entirely header CRC
    nop [15]

    wait 0 edge 0 [15]        ; skip last two CRC bits in byte 5
    set x, 5
cycle_bit:
    in pins, 1 [3]            ; ticks 17, 22, ..., 42
    jmp x--, cycle_bit
    jmp y--, payload
    jmp tail                  ; zero length

; Autopush delivers pairs of payload bytes in wire order.
payload:
    wait 0 edge 0 [5]
    set x, 7
payload_bit:
    in pins, 1 [3]
    jmp x--, payload_bit
    jmp y--, payload

; From the last byte's BSS fall, the CRC ends at nominal tick 195
; and FES ends at 205. At 241/242 any DTS has begun, and a static
; frame is still in idle. Wait out a long DTS before looking for TSS.
tail:
    set x, 5
skip_tail:
    jmp x--, skip_tail [31]
    wait 1 pin 0
.wrap
