; Qi Power Receiver -> Power Transmitter packet transmitter (load-modulation
; data line), differential bi-phase at f_CLK = 2 kHz.
;
; Configuration (handin.py): CLKDIV = 499, so one tick = 500 clocks = 10 us at
; 50 MHz; one bit (t_CLK, 500 us) = 50 ticks, half a bit = 25 ticks.
; OUT_BASE = IN_BASE = 8 (the Qi line, uo_out[0]), OUT_COUNT = 1, LOOPBACK on,
; so `mov pins, ~pins` toggles the line. OUT_RIGHT (bytes LSB first),
; IN_RIGHT (ISR shifts right: used to divide the header), PULL_THRESH = 8
; (the OSR count counts the 8 data bits), CRC_OUT with CRCPOLY = 0x0100: an
; 8-bit "CRC" with polynomial x^8 + 1 is a running XOR of the bytes, so the
; CRC register ends up holding the checksum (bit-reversed, left-justified)
; and `mov osr, ::crc` gives the checksum byte itself.
;
; Registers while sending: OSR = current byte, X = current bit (then the
; parity bit), ISR = parity accumulator (0xFFFF = even number of ONEs so
; far), Y = bytes still to frame after the current one, counting the
; checksum, CRC = running XOR.
;
; Every bit is 50 ticks; the comment "tN" is the tick within the bit at
; which the instruction starts (t0 = the bit's leading transition).

idle:
    set x, 4
quiet:
    jmp x--, quiet [31]     ; 5 x 32 ticks = 1.6 ms of quiet after a packet
    pull block              ; header byte
    in osr, 8               ; ISR = h << 8
    in null, 13             ; ISR = h >> 5
    mov x, isr              ; s = h >> 5 (0..7)
    set y, 2                ; 0x00-0x1F: N = 1, Y = N + 1 = 2
    jmp !x, start
    in osr, 7               ; ISR = (h & 127) << 9
    set y, 4
    skip x>=y
    jmp small               ; s 1..3: 0x20-0x7F
    set y, 7
    skip x>=y
    jmp mid                 ; s 4..6: 0x80-0xDF
    in null, 11             ; 0xE0-0xFF: ISR = (h & 127) >> 2 = 24 + (h - 0xE0) / 4
    set y, 2
    mov y, ~y               ; -3:  N + 1 = 21 + (h - 0xE0) / 4
    jmp addisr
small:
    in null, 13             ; ISR = h >> 4 = 2 + (h - 0x20) / 16
    set y, 1                ; N + 1 = 3 + (h - 0x20) / 16
    jmp addisr
mid:
    in null, 12             ; ISR = (h - 0x80) / 8
    set y, 9                ; N + 1 = 9 + (h - 0x80) / 8
addisr:
    mov y, y + isr
start:
    mov crc, null           ; checksum accumulator
    mov isr, ~null          ; parity accumulator: zero ONEs so far (even)
    set x, 13               ; 14 preamble ONEs
pre:
    mov pins, ~pins         ; t0
    nop [23]                ; t1..t24
    mov pins, ~pins         ; t25
    nop [22]                ; t26..t48
    jmp x--, pre            ; t49
frame:                      ; start bit, ZERO
    mov pins, ~pins         ; t0
    nop [31]                ; t1..t32
    nop [16]                ; t33..t49
dbit:                       ; 8 data bits, LSB first
    mov pins, ~pins         ; t0
    out x, 1                ; t1   (also feeds the XOR checksum)
    skip !xodd              ; t2
    mov isr, ~isr [20]      ; t3..t23  parity: count a ONE
    skip !xodd              ; t24
    mov pins, ~pins         ; t25  mid-bit transition of a ONE
    jmp !osre, dbit [23]    ; t26..t49
parity:
    mov pins, ~pins         ; t0
    mov x, isr              ; t1   0xFFFF if the data had an even number of ONEs
    nop [21]                ; t2..t23
    skip !xodd              ; t24
    mov pins, ~pins         ; t25  parity ONE
    mov isr, ~null [23]     ; t26..t49  reset the parity for the next byte
stop:                       ; stop bit, ONE
    mov pins, ~pins         ; t0
    nop [23]                ; t1..t24
    mov pins, ~pins         ; t25
    jmp !y, closing         ; t26  the checksum was the last byte
    jmp y--, next           ; t27  (Y != 0 here: always jumps)
next:
    jmp !y, checksum        ; t28
    pull block [19]         ; t29..t48  next message byte
    jmp frame               ; t49
checksum:
    mov osr, ::crc [19]     ; t29..t48  checksum byte, OSR count 0
    jmp frame               ; t49
closing:
    nop [22]                ; t27..t49
    mov pins, ~pins         ; t0 of the next bit: the closing transition
