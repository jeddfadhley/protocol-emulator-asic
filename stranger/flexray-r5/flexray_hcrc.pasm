; FlexRay header CRC, engine 1. Loopback is on: `in pins, 1` reads pin 8,
; the TxD line engine 0 drives. Engine 0 sets flag 0 at tick 39 of a frame
; (ticks from the TSS falling edge; bit n starts at tick 5n, TSS = 7 bits).
; This engine samples the 20 header bits sync, startup, id, length from the
; line in the middle of each bit (tick 5n + 2), feeding its CRC unit
; (CRC_IN, 11-bit poly 0x385 << 5 = 0x70A0, init 0x01A << 5), then drives
; the 11 header CRC bits onto pin 8 at their bit starts (bits 37, 40-47,
; 50-51), where engine 0 writes nothing. Engine 0 reads them back.
;
; Config: OUT_BASE = IN_BASE = 8, OUT_COUNT = 1, SHIFT = CRC_IN only.

.program flexray_hcrc
.wrap_target
    mov isr, null
    set x, 26                   ; 0x1A
    in x, 5
    in null, 5                  ; ISR = 0x01A << 5
    mov crc, isr                ; header CRC init
    wait 1 flag 0   [26]        ; completes at tick 40; next at 67
; byte 0, bits 13..17: sync, startup, id[10:8]
    in pins, 1      [4]         ; 67
    in pins, 1      [4]
    in pins, 1      [4]
    in pins, 1      [4]
    in pins, 1      [4]         ; 87
    nop             [9]
; byte 1, bits 20..27: id[7:0]
    in pins, 1      [4]         ; 102
    in pins, 1      [4]
    in pins, 1      [4]
    in pins, 1      [4]
    in pins, 1      [4]
    in pins, 1      [4]
    in pins, 1      [4]
    in pins, 1      [4]         ; 137
    nop             [9]
; byte 2, bits 30..36: length[6:0]
    in pins, 1      [4]         ; 152
    in pins, 1      [4]
    in pins, 1      [4]
    in pins, 1      [4]
    in pins, 1      [4]
    in pins, 1      [4]
    in pins, 1      [1]         ; 182
    mov osr, crc                ; 184: header CRC, left-justified
    out pins, 1     [4]         ; 185 bit 37: hcrc[10]
    nop             [9]         ; BSS of byte 3 (engine 0)
    out pins, 1     [4]         ; 200 bits 40..47: hcrc[9:2]
    out pins, 1     [4]
    out pins, 1     [4]
    out pins, 1     [4]
    out pins, 1     [4]
    out pins, 1     [4]
    out pins, 1     [4]
    out pins, 1     [4]
    nop             [9]         ; BSS of byte 4 (engine 0)
    out pins, 1     [4]         ; 250 bits 50, 51: hcrc[1:0]
    out pins, 1                 ; 255 (engine 0 drives bit 52 at 260)
.wrap
