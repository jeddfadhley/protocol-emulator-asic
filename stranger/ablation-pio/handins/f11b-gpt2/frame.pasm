.program frame
.side_set 1
; Pin 2 high while serving message bits, pin 7 holds each bit.
; SET drives A and B until the pair engine takes over.
.wrap_target
    pull                 side 0
    out y, 4             side 0     ; N
    mov osr, y           side 0
    out null, 12         side 0     ; transmit just the low nibble of N
    set flag, 2          side 0     ; initialize CRC and start 4U timer
    set pins, 2          side 0
    wait 1 flag 4        side 0
    set pins, 0          side 0
    wait 1 flag 4        side 0
    set pins, 1          side 0
    wait 1 flag 4        side 0
    set pins, 3          side 0
    wait 1 flag 4        side 0
    set flag, 0          side 1     ; 2U to first lead
    set x, 3             side 1
bitloop:
    wait 1 flag 1        side 1
    out pins, 1          side 1
    set flag, 2          side 1     ; fold this bit into the CRC
    jmp x--, bitloop     side 1
    jmp !y, checksum     side 1 [2] ; wait for final update
    pull                 side 1
    set x, 7             side 1
    jmp y--, bitloop     side 1
checksum:
    mov osr, pins        side 1     ; CRC in bits 15:8
checkbit:
    wait 1 flag 1        side 1
    out pins, 1          side 1
    jmp !osre, checkbit  side 1 [3] ; threshold 8, hold through sample
    mov pins, null       side 0     ; zero fill to end of current pair
    wait 1 flag 3        side 0
    clr flag, 1          side 0     ; discard any fill requests
    set x, 15            side 0
gap:
    jmp x--, gap         side 0 [15]
.wrap
