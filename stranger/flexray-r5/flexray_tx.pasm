; FlexRay frame transmitter, engine 0 (channel A TxD on pin 8 = uo_out[0]).
; 50 MHz, CLKDIV 0: one tick = one clock; one bit = 5 ticks (100 ns).
;
; Config (handin.py): OUT_BASE = SET_BASE = IN_BASE = 8, OUT_COUNT = SET_COUNT = 1,
; SHIFT: CRC_IN | CRC_OUT | CRC32, CRCPOLY = 0x5D6D, CRCPOLY_X = 0xCB00
; (frame CRC-24 0x5D6DCB, left-justified in {V, H}). Loopback is on, so
; `in pins, 1` reads back pin 8 (the header CRC bits that engine 1 drives).
;
; TX FIFO per frame (from packet RAM by DMA):
;   word0 = 0 | ppi | nfi | sync | startup | id[10:0]
;   word1 = len[6:0] | cycle[5:0] | dynamic | 0 | 0      (len = payload words)
;   then len data words, each = data[2i] << 8 | data[2i+1]
;
; Timeline (ticks from the TSS falling edge, bit n starts at tick 5n):
;   TSS bits 0..6 (7 bits), FSS bit 7, byte k: BSS at bits 8+10k, 9+10k,
;   data bits 10+10k .. 17+10k. Every pin write below lands on a tick 5n.
; Every path takes a fixed number of ticks: no stall inside a frame
; (the DMA has the whole message in the FIFO/RAM before the frame starts).

.program flexray_tx
.wrap_target
idle:
    nop             [31]
    nop             [31]        ; > 12 bit times of idle before anything else
    ; frame CRC init 0xFEDCBA, left-justified: H = 0xBA00, V = 0xFEDC
    set x, 23                   ; 10111
    in x, 5
    set x, 8                    ; 01000
    in x, 5
    in null, 6                  ; ISR = 0xBA00
    mov crc, isr
    mov crc, crc swap           ; H = 0xBA00
    set x, 15
    in x, 4
    set x, 14
    in x, 4
    set x, 13
    in x, 4
    set x, 12
    in x, 4                     ; ISR = 0xFEDC
    mov crc, isr                ; V = 0xFEDC
wait_frame:
    pull block                  ; word0: wait for a frame
; ---- TSS (7 bits LOW) and FSS ----
    set pins, 0     [31]        ; tick 0
    nop             [2]         ; 32..34
    set pins, 1     [3]         ; 35 FSS
    set flag, 0                 ; 39: start engine 1 (header CRC)
; ---- header byte 0: reserved, ppi, nfi, sync, startup, id[10:8] ----
    set pins, 1     [4]         ; 40 BSS
    set pins, 0     [4]         ; 45
    out pins, 1     [4]         ; 50
    out pins, 1     [4]
    out pins, 1     [4]
    out pins, 1     [4]
    out pins, 1     [4]
    out pins, 1     [4]
    out pins, 1     [4]
    out pins, 1     [4]
; ---- header byte 1: id[7:0] ----
    set pins, 1     [4]         ; 90
    set pins, 0     [4]
    out pins, 1     [4]         ; 100
    out pins, 1     [4]
    out pins, 1     [4]
    out pins, 1     [4]
    out pins, 1     [4]
    out pins, 1     [4]
    out pins, 1     [4]
    out pins, 1     [4]
; ---- header byte 2: length[6:0], hcrc[10] ----
    set pins, 1                 ; 140 BSS
    pull block                  ; 141 word1
    mov y, osr                  ; 142
    out x, 7                    ; 143 X = payload length (words)
    mov osr, y                  ; 144 word1 back in the OSR
    set pins, 0     [3]         ; 145
    jmp x--, b2                 ; 149 X = len - 1 (0xFFFF when len = 0)
b2:
    out pins, 1     [4]         ; 150 length bits
    out pins, 1     [4]
    out pins, 1     [4]
    out pins, 1     [4]
    out pins, 1     [4]
    out pins, 1     [4]
    out pins, 1     [4]
    nop             [1]         ; 185 hcrc[10]: engine 1 drives the pin
    in pins, 1      [2]         ; 187 read it back into the frame CRC
; ---- header byte 3: hcrc[9:2] ----
    set pins, 1     [4]         ; 190
    set pins, 0     [4]
    nop             [1]         ; 200
    in pins, 1      [2]
    nop             [1]
    in pins, 1      [2]
    nop             [1]
    in pins, 1      [2]
    nop             [1]
    in pins, 1      [2]
    nop             [1]
    in pins, 1      [2]
    nop             [1]
    in pins, 1      [2]
    nop             [1]
    in pins, 1      [2]
    nop             [1]
    in pins, 1      [2]
; ---- header byte 4: hcrc[1:0], cycle[5:0] ----
    set pins, 1     [4]         ; 240
    set pins, 0     [4]
    nop             [1]         ; 250
    in pins, 1      [2]
    nop             [1]
    in pins, 1      [2]
    out pins, 1     [4]         ; 260 cycle count
    out pins, 1     [4]
    out pins, 1     [4]
    out pins, 1     [4]
    out pins, 1     [4]
    out pins, 1     [1]         ; 285
    out y, 2                    ; 287 Y = dynamic << 1 (n = 2: not fed to the CRC)
    skip !xneg                  ; 288
    jmp crcsec                  ; 289 no payload: straight to the CRC
; ---- payload: one 16-bit word (two bytes) per pass, 100 ticks ----
dloop:
    set pins, 1     [3]         ; BSS
    pull block
    set pins, 0     [4]
    out pins, 1     [4]
    out pins, 1     [4]
    out pins, 1     [4]
    out pins, 1     [4]
    out pins, 1     [4]
    out pins, 1     [4]
    out pins, 1     [4]
    out pins, 1     [4]
    set pins, 1     [4]         ; BSS
    set pins, 0     [4]
    out pins, 1     [4]
    out pins, 1     [4]
    out pins, 1     [4]
    out pins, 1     [4]
    out pins, 1     [4]
    out pins, 1     [4]
    out pins, 1     [4]
    out pins, 1     [3]
    jmp x--, dloop
; ---- frame CRC, 24 bits = 3 bytes ----
crcsec:
    set pins, 1                 ; BSS
    mov osr, crc                ; CRC[23:8]
    nop             [2]
    set pins, 0     [4]
    out pins, 1     [4]
    out pins, 1     [4]
    out pins, 1     [4]
    out pins, 1     [4]
    out pins, 1     [4]
    out pins, 1     [4]
    out pins, 1     [4]
    out pins, 1     [4]
    set pins, 1     [4]         ; BSS
    set pins, 0     [4]
    out pins, 1     [4]
    out pins, 1     [4]
    out pins, 1     [4]
    out pins, 1     [4]
    out pins, 1     [4]
    out pins, 1     [4]
    out pins, 1     [4]
    out pins, 1     [4]
    set pins, 1                 ; BSS
    mov osr, crc                ; feeding its own bits shifted the CRC: V = CRC[7:0] << 8
    nop             [2]
    set pins, 0     [4]
    out pins, 1     [4]
    out pins, 1     [4]
    out pins, 1     [4]
    out pins, 1     [4]
    out pins, 1     [4]
    out pins, 1     [4]
    out pins, 1     [4]
    out pins, 1     [4]
; ---- FES, then DTS for a dynamic frame ----
    set pins, 0     [4]         ; FES LOW
    set pins, 1     [3]         ; FES HIGH
    jmp !y, fin                 ; static frame: stay HIGH (idle)
    set pins, 0     [9]         ; DTS: 2 bits LOW
    set pins, 1     [4]         ; DTS: 1 bit HIGH, then idle
fin:
    set pins, 1                 ; line HIGH (idle)
.wrap
