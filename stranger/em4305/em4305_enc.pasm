.program em4305_enc
; EM4305 command encoder (engine 1, CLKDIV 0). Builds the reader->tag frame
; bit by bit and hands each bit to the modulator (engine 0) through flags:
; wait for flag 3 (slot request), then set flag 0 for a "0" (gap), nothing
; for a "1", flag 1 for the first field stop.
;
; Frame: [20 idle slots] FFS, 0, cmd c1 c2 c3 + row parity,
;        [address a0..a5 + row parity, if the header says so],
;        4 x (8 data bits + row parity), 8 column-parity bits, stop 0.
; All parities are computed here:
;   row parity: ISR toggles between 0 and 0xFFFF on every 1 bit
;   column parity: the CRC unit, poly 0x0100 (x^8 + 1 on CRC[15:8]) is an
;     8-stage XOR delay line, so after the 32 data bits CRC[15:8] holds the
;     XOR of the four bytes, column 0 at bit 15. Fed by every `out x, 1`.
;
; TX FIFO words (MSB first, wire order):
;   header: [15:13] c1 c2 c3, [12] has_addr, [11:6] a0..a5 (LSB first)
;   then 4 words, one per data byte, the byte in [15:8].
; Config: SHIFT.CRC_OUT, CRCPOLY = 0x0100, PULL_THRESH = 8 (so `jmp !osre`
; ends a byte after 8 bits), no autopull.
.wrap_target
idle:
    set y, 19
pre:
    wait 1 flag 3          ; 20 slots of plain carrier (> 300 fc after
    jmp y--, pre           ;  the last gap: the decoder closes the frame)
    skip txdata
    jmp idle               ; nothing to send: keep the carrier on
    wait 1 flag 3          ; first field stop
    set flag, 1
    wait 1 flag 3          ; logic zero
    set flag, 0
    pull                   ; header
    mov isr, null
    set y, 2
cmd:
    out x, 1
    skip !xodd
    mov isr, ~isr
    wait 1 flag 3
    skip xodd
    set flag, 0
    jmp y--, cmd
    mov x, isr             ; row parity of the command
    wait 1 flag 3
    skip xodd
    set flag, 0
    out x, 1               ; has_addr
    jmp !x, data
    mov isr, null
    set y, 5
addr:
    out x, 1
    skip !xodd
    mov isr, ~isr
    wait 1 flag 3
    skip xodd
    set flag, 0
    jmp y--, addr
    mov x, isr             ; row parity of the address
    wait 1 flag 3
    skip xodd
    set flag, 0
data:
    mov crc, null          ; column parity starts with the data
    set y, 3
byte:
    pull
    mov isr, null
bit:
    out x, 1
    skip !xodd
    mov isr, ~isr
    wait 1 flag 3
    skip xodd
    set flag, 0
    jmp !osre, bit         ; 8 bits (PULL_THRESH = 8)
    mov x, isr             ; row parity
    wait 1 flag 3
    skip xodd
    set flag, 0
    jmp y--, byte
    mov osr, crc           ; column parity, column 0 first
col:
    out x, 1
    wait 1 flag 3
    skip xodd
    set flag, 0
    jmp !osre, col
    wait 1 flag 3          ; stop bit 0
    set flag, 0
.wrap
