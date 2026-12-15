; FlexRay header CRC (engine 1): CRC-11, poly 0x385, init 0x01A, over the
; 20 bits sync, startup, ID[10:0], length[6:0]. Left-justified in the
; 16-bit CRC unit: CRCPOLY = 0x385 << 5 = 0x70A0, Y = init = 0x01A << 5.
; Config: OUT_BASE = 1, CRC_OUT, CRC preset 0x0340.
;
; TX FIFO words per frame: header bits 1-16, then len << 9.
; Publishes HCRC on pins 1-11 (bit i on pin 1+i) and raises flag 0;
; waits for flag 1 (engine 0 done with the previous one; the host raises
; it once at the start) before changing the pins.

.program flexray_hcrc
.wrap_target
    pull                    ; header bits 1-16
    out null, 3             ; reserved, PPI, NF: not in the header CRC
    set x, 12
h0: out null, 1             ; sync, startup, ID[10:0]: 13 bits fed
    jmp x--, h0
    pull                    ; len << 9
    set x, 6
h1: out null, 1             ; length[6:0]: 7 bits fed
    jmp x--, h1
    mov osr, crc            ; HCRC in the top 11 bits
    wait 1 flag 1           ; engine 0 no longer reads the old one
    out pins, 11            ; HCRC[i] -> pin 1 + i
    set flag, 0
    mov crc, y              ; preset for the next frame
.wrap
