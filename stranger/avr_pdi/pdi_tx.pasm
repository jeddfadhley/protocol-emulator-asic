.program pdi_tx
; AVR PDI programmer (controller) physical layer: synchronous UART frames
; on PDI_DATA, clocked by PDI_CLK (side-set). Each frame is
;   start(0), 8 data bits LSB first, even parity, stop(1), idle(1)
; = 12 clock periods. DATA changes while CLK is low (at the falling edge);
; the device and the decoder sample it on the rising edge.
; The parity bit is computed on chip by the CRC unit used as a 1-bit CRC
; (CRCPOLY = 0x8000, CRC_OUT): after the 8 data bits CRC[15] = XOR of them.
;
; Host word: bits 7:0 = byte to send. Bit 15 set = receive slot: release
; DATA (pindirs 0, the pull-up holds it high) and clock 12 periods so the
; device can answer (LDS / LD / LDCS replies).
; Config: side_base = CLK, out_base = set_base = DATA, set_count = 1,
; out_right, CRC_OUT, CRCPOLY = 0x8000.
.side_set 1
top:
.wrap_target
    pull                side 1      ; idle: CLK high, no clocking
    mov x, osr          side 1
    skip !xneg          side 1      ; bit 15 set -> receive slot
    jmp rxslot          side 1
    mov crc, null       side 1      ; parity accumulator = 0
    set x, 7            side 1
    set pins, 0         side 0 [1]  ; start bit
    nop                 side 1 [1]
bit:
    out pins, 1         side 0 [1]  ; data bit, LSB first (feeds CRC)
    jmp x--, bit        side 1 [1]
    mov osr, ::crc      side 0      ; parity (CRC[15]) to OSR bit 0
    out pins, 1         side 0      ; even parity bit
    nop                 side 1 [1]
    set pins, 1         side 0 [1]  ; stop bit
    nop                 side 1 [1]
    nop                 side 0 [1]  ; idle bit (second stop bit)
    nop                 side 1 [1]
.wrap
rxslot:
    set pindirs, 0      side 1      ; release DATA to the device
    set x, 11           side 1
rxbit:
    nop                 side 0 [1]  ; 12 clock periods
    jmp x--, rxbit      side 1 [1]
    set pindirs, 1      side 1      ; drive DATA again (still high)
    jmp top             side 1
