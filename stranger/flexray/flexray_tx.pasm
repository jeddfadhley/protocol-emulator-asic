; FlexRay static frame transmitter (engine 0), 10 Mbit/s: 5 ticks per bit
; at CLKDIV = 0 (50 MHz). NRZ on pin 0, idle (recessive) high.
;
; v6 ISA §2.1: at CLKDIV 0 an uncached JMP costs two clocks, taken or
; falling through. Each bit loop uses OUT [2] (three clocks) + JMP (two).
; The BSS paths below use the same five-clock budget.
;
; Frame: TSS (6 bits low), FSS (1), then every byte as BSS (1, 0) + 8 bits
; MSB first: 5 header bytes, 2*L payload bytes, 3 frame-CRC bytes; then
; FES (0, 1) and at least 12 bits of idle (channel idle delimiter).
;
; Config (attempt.py): OUT_BASE = SET_BASE = 0, SET_COUNT = 1, IN_BASE = 3,
; PULL_THRESH = 8 (so `jmp !osre` counts 8 bits of a byte), CRC_OUT,
; CRC32 with poly {0x5D6D, 0xCB00} (CRC-24 0x5D6DCB, left-justified),
; Y = 0xE636 (see below). Loopback on: engine 1 leaves the 11-bit header
; CRC on pins 1-11 (bit i on pin 1+i) and raises flag 0; engine 0 raises
; flag 1 when it no longer needs those pins.
;
; TX FIFO words per frame (host only packs fields, computes nothing):
;   len << 9                       (payload length in 16-bit words, 7 bits)
;   header bits 1-16               (reserved, PPI, NF, sync, startup, ID[10:0])
;   cycle << 8                     (6 bits, bits 13-8)
;   L payload words                (two bytes each, first byte high)
;
; The frame CRC (init 0xFEDCBA) is made on chip: V = 0xE636, H = 0, then
; three zero bits fed through the CRC give {V, H} = {0xFEDC, 0xBA00}.
; Every frame bit 1..(40 + 16 L) is sent with `out pins, 1`, which feeds
; the CRC; FSS and BSS bits are sent with `set pins` and are not fed.

.program flexray_tx
.wrap_target
    pull                    ; len << 9
    out isr, 7              ; ISR = len (not fed: n = 7)
    mov x, isr              ; X = payload words left
    mov crc, null
    mov crc, crc swap       ; H = 0
    mov crc, y              ; V = 0xE636
    out null, 1             ; three zeros through the CRC (OSR rest is 0)
    out null, 1
    out null, 1             ; {V, H} = {0xFEDC, 0xBA00}
    wait 1 flag 0           ; header CRC is on pins 1-11
    in pins, 9              ; ISR = len[6:0] : HCRC[10:2]  (pins 3-11)
    pull                    ; header bits 1-16
    set pins, 0 [29]        ; TSS: 6 bits low
    set pins, 1 [4]         ; FSS
    set pins, 1 [4]         ; BSS
    set pins, 0 [4]
b0: out pins, 1 [2]         ; byte 0: reserved, PPI, NF, sync, startup, ID[10:8]
    jmp !osre, b0
    set pins, 1 [4]
    set pins, 0 [3]
    mov osr, osr            ; restart the 8-bit count
b1: out pins, 1 [2]         ; byte 1: ID[7:0]
    jmp !osre, b1
    set pins, 1 [4]
    set pins, 0 [3]
    mov osr, isr
b2: out pins, 1 [2]         ; byte 2: length[6:0], HCRC[10]
    jmp !osre, b2
    set pins, 1 [4]
    set pins, 0 [3]
    mov osr, osr
b3: out pins, 1 [2]         ; byte 3: HCRC[9:2]
    jmp !osre, b3
    set pins, 1 [4]
    set pins, 0 [3]
    mov osr, pins           ; bits 15, 14 = pins 2, 1 = HCRC[1:0]
    out pins, 1 [4]         ; HCRC[1]
    out pins, 1 [1]         ; HCRC[0]
    set flag, 1             ; pins no longer needed
    pull                    ; cycle << 8
    out null, 2             ; count 2: six bits left in this byte
b4: out pins, 1 [2]         ; byte 4: cycle[5:0]
    jmp !osre, b4
    set pins, 1 [2]         ; BSS 1 of the next byte (payload or CRC)
    jmp !x, crc
pay:
    set pins, 0 [2]
    pull                    ; payload word
    jmp x--, pa             ; count it (falls through either way)
pa: out pins, 1 [2]
    jmp !osre, pa
    set pins, 1 [4]
    set pins, 0 [3]
    mov osr, osr
pb: out pins, 1 [2]
    jmp !osre, pb
    set pins, 1             ; 1 + 2 + 2 clocks on either path
    jmp !x, crc1
    jmp pay
crc1:
    nop [1]                 ; evens the paths into the CRC
crc:
    set pins, 0             ; BSS 0, and snapshot the CRC: 5 ticks
    mov crc, crc swap
    mov x, crc              ; X = H (CRC[7:0] in the top byte)
    mov crc, crc swap
    mov osr, crc            ; OSR = V (CRC[23:8])
c0: out pins, 1 [2]
    jmp !osre, c0
    set pins, 1 [4]
    set pins, 0 [3]
    mov osr, osr
c1: out pins, 1 [2]
    jmp !osre, c1
    set pins, 1 [4]
    set pins, 0 [3]
    mov osr, x
c2: out pins, 1 [2]
    jmp !osre, c2
    set pins, 0 [4]         ; FES: 0
    set pins, 1 [31]        ; FES: 1, then idle
    nop [31]
    nop [31]
.wrap
