.program can_rx_line
; CAN 2.0A receiver with ACK using the line helper (v5 stage 5): bit timing
; (hard sync on falling edges, sample point), destuffing and the end of
; frame (a stuff error on the recessive EOF) in pe_line. Compare can_rx.pasm,
; which fills all 64 words doing that in firmware.
;
; Pins: IN_BASE = 12 (RX_BIT, RX_CLK), JMP_PIN = 14 (RX_EVT), TXD =
; SET_BASE (1 = recessive). LINECFG: RX_PIN = RXD, EN, NRZ, STUFF 5,
; SYNC_FALL; BITINC 1311 (50 clocks per bit, 1 Mbit/s), SAMPLE 0xC0 (75%).
; Config: CLKDIV 0, SET_COUNT 1, CRC_IN, CRCPOLY 0x8B32, AUTOPUSH (16).
; Words per frame (MSB first, right-aligned): ID+RTR+IDE+r0 (14 bits),
; DLC (4 bits, as sent: 9-15 mean 8 data bytes, as in can_rx), the data
; and CRC bits 8 x min(DLC, 8) + 15 at 16 a time, the remainder (0-15
; bits, possibly an empty word), then 0xFFFF (acknowledged) or 0xFFFE.
; Standard data frames only, as can_rx.
; Accepted subset: a frame is acknowledged when its CRC is right; the CRC
; delimiter is not checked (the ACK goes out one bit after it whatever its
; level), and neither are the ACK delimiter and EOF bits beyond what
; pe_line's stuff error on the recessive EOF reports. A real controller
; would flag a form error on a dominant delimiter; this one does not.
.define ACK_WAIT 5
.define ACK_HOLD 16
start:
    set pins, 1                   ; release TXD
    wait 1 pin 0                  ; a recessive bit
    wait 0 pin 0                  ; SOF (hard sync in pe_line)
    mov crc, null
    set x, 13                     ; ID, RTR, IDE, r0
head:
    wait any edge 1
    jmp pin, idle                 ; an event: no frame after all
    in pins, 1
    jmp x--, head
    push noblock
    set x, 3                      ; DLC
dlc:
    wait any edge 1
    jmp pin, error
    in pins, 1
    jmp x--, dlc
    mov x, isr
    push noblock
    set y, 8
    skip x<y
    mov x, y                      ; DLC 9-15 also mean 8 bytes (can_rx.pasm)
    mov x, x + x                  ; 8 x DLC data bits + 15 CRC bits - 1
    mov x, x + x
    mov x, x + x
    set y, 14
    mov x, x + y
body:
    wait any edge 1
    jmp pin, error                ; a stuff error
    in pins, 1                    ; (into the CRC)
    jmp x--, body
    push noblock                  ; the remainder
    mov x, crc                    ; 0 after a good CRC
    jmp !x, good
error:
    mov x, ~null
    mov x, x + x                  ; 0xFFFE
    in x, 16
    jmp idle
good:
    wait any edge 1               ; the CRC delimiter, seen at 75% of it
    nop                     [ACK_WAIT]
    set pins, 0             [31]  ; the ACK slot: one bit dominant
    nop                     [ACK_HOLD]
    set pins, 1
    mov x, ~null
    in x, 16                      ; 0xFFFF: acknowledged
idle:
    wait 1 pin 2                  ; the end of the frame: a stuff error on the EOF
    jmp start
