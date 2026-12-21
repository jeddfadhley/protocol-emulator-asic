; SEESAW receiver, engine 2: CRC-8, polynomial 0x1D, two bits per digit.
; In: pins 1-2 = digit (in_base 1), VALID = pin 3 (jmp_pin), flag 0 = "take it".
; Out: CRCOK = pin 4 (set_base 4), valid from soon after the end-of-frame flag.
; OSR = {CRC register (8), next data bits, zeros}, shifting left.  The data
; enters below the register, so after T, data and C it is 0 for a good frame.
; For each bit: c7 out; if it was 1, XOR 0x1D into the register, as pieces
; "3 as they are, 3 inverted, 1 as it is, 1 inverted, the rest".
.program seesaw_crc
feed:
    out x, 8
    in x, 8
    in pins, 2
    in null, 6
    mov osr, isr
    set y, 1
bit:
    out x, 1
    jmp !x, shifted
    out x, 3
    in x, 3
    out x, 3
    mov x, ~x
    in x, 3
    out x, 1
    in x, 1
    out x, 1
    mov x, ~x
    in x, 1
    out x, 8
    in x, 8                 ; 16 bits in ISR
    mov osr, isr
shifted:
    jmp y--, bit
    wait 1 flag 0
    jmp pin, feed
    mov x, osr              ; end of frame: remainder 0?
    set pins, 1
    jmp !x, reset
    set pins, 0
reset:                      ; register = 0xB3: init 0xFF and T's four 0 bits.
    set x, 21               ; 10101 000 stepped 27 times gives it (crcconst.py)
    mov osr, ::x
    set y, 26
    jmp bit
