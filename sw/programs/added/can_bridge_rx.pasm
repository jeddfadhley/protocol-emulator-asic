.program can_bridge_rx
; CAN receiver for an engine-to-engine bridge: can_rx_line (the line decoder
; does bit timing, hard sync and destuffing), plus extended frames, one byte
; per word, and after each frame 4 pad words and a flag for the transmitting
; engine (the doorbell contract of docs/bridge.md). docs/can-uart-bridge.md.
;
; Pins: IN_BASE = 12 (RX_BIT, RX_CLK), JMP_PIN = 14 (RX_EVT), TXD =
; SET_BASE (1 = recessive). LINECFG: RX_PIN = RXD, EN, NRZ, STUFF 5,
; SYNC_FALL; BITINC 65536 / (bit clocks), SAMPLE 0xC0 (75%). One bit is 50
; ticks: CLKDIV 0 at 1 Mbit/s, 1 at 500 kbit/s, 3 at 250 kbit/s (50 MHz).
; Config: SET_COUNT 1, CRC_IN, CRCPOLY 0x8B32, AUTOPUSH, PUSH_THRESH 8.
;
; Words per frame, bits right-aligned, oldest first, each at most 8 bits
; until the status word:
;   standard: ID[10:3]; ID[2:0] RTR IDE (5 bits, IDE = 0); r0 DLC (5 bits)
;   extended: ID[28:21]; ID[20:18] SRR IDE (5 bits, IDE = 1); ID[17:10];
;             ID[9:2]; ID[1:0] RTR r1 (4 bits); r0 DLC (5 bits)
;   then min(DLC, 8) data bytes, CRC[14:7], CRC[6:0], and a status word:
;   0xFFFF = acknowledged, 0xFFFE = an error (CRC or stuffing; a stuff
;   error ends the frame early, so fewer words come before it).
; Then 4 pads (0xFFFF) and flag 1 after even frames, flag 2 after odd ones
; (OSR = 0 or ~0 holds the parity). Data frames only: a remote frame, or a
; recessive r0 or r1, gives a CRC error and no ACK.
.define ACK_WAIT 7                 ; can_rx_line: 5. 7 centres the ACK at 500 kbit/s
.define ACK_HOLD 16
start:
    set pins, 1                   ; release TXD
    wait 1 pin 0                  ; a recessive bit
    wait 0 pin 0                  ; SOF (hard sync in pe_line)
    mov crc, null
    set x, 12                     ; ID, RTR (SRR), IDE
head:
    wait any edge 1
    jmp pin, error                ; an event inside the header
    in pins, 1
    jmp x--, head
    mov x, isr                    ; bit 0: IDE (r1 on the second pass)
    skip !xodd
    jmp ext
    push noblock
    set x, 4                      ; r0, DLC
dlc:
    wait any edge 1
    jmp pin, error
    in pins, 1
    jmp x--, dlc
    mov x, isr
    push noblock
    set y, 8
    skip x<y
    mov x, y                      ; DLC 9-15 also mean 8 bytes
    mov x, x + x                  ; 8 x bytes + 15 CRC bits - 1
    mov x, x + x
    mov x, x + x
    set y, 14
    mov x, x + y
body:
    wait any edge 1
    jmp pin, error                ; a stuff error
    in pins, 1                    ; (into the CRC)
    jmp x--, body
    push noblock                  ; CRC[6:0]
    mov x, crc                    ; 0 after a good CRC
    jmp !x, good
error:
    mov x, ~null
    mov x, x + x                  ; 0xFFFE
    in x, 16                      ; the status word (autopush)
    jmp pads
ext:                              ; IDE recessive: 20 more bits, ID[17:0] RTR r1
    push noblock
    set x, 19
    jmp head
good:
    wait any edge 1               ; the CRC delimiter, seen at 75% of it
    nop                     [ACK_WAIT]
    set pins, 0             [31]  ; the ACK slot: one bit dominant
    nop                     [ACK_HOLD]
    set pins, 1
    mov x, ~null
    in x, 16                      ; 0xFFFF: acknowledged
pads:
    mov x, ~null
    in x, 16                      ; 4 pads
    in x, 16
    in x, 16
    in x, 16
    mov y, osr                    ; the doorbell: flag 1, then 2, alternately
    mov osr, ~osr
    jmp !y, even
    set flag, 2
    jmp idle
even:
    set flag, 1
idle:
    wait 1 pin 2                  ; the end of the frame: a stuff error on the EOF
    jmp start
