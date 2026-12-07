; XY2-100 transmitter: 16-bit position frames, one per TX FIFO word.
; Pins: DATA = OUT_BASE = SET_BASE (set_count 1); side-set bit 0 = CLK
; (SIDE_BASE), bit 1 = SYNC (SIDE_BASE + 1).
; Frame: 20 bits; bit = rising CLK edge (data/sync change) then falling edge
; (receiver samples). Bits 0-2 = type 001, bits 3-18 = position MSB first,
; bit 19 = even parity; SYNC high for bits 0-18, low for bit 19.
; Parity: CRC unit as a 1-bit CRC (CRCPOLY = 0x8000, CRC_OUT on) fed by each
; data `out`, preloaded with 1 for the type bit that is 1.
; Each half bit is 1 + D ticks.
.side_set 2
.define D 3
.wrap_target
    pull block          side 0b01         ; CLK high (ends the previous parity bit); wait for a word
    set pins, 0         side 0b11 [D]     ; bit 0 = 0, SYNC high
    set x, 1            side 0b10 [D]     ; falling edge
    set pins, 0         side 0b11 [D]     ; bit 1 = 0 (rising edge)
    mov crc, ::x        side 0b10 [D]     ; CRC = 0x8000: parity of the type bits
    set pins, 1         side 0b11 [D]     ; bit 2 = 1
    set x, 15           side 0b10 [D]
bitloop:
    out pins, 1         side 0b11 [D]     ; position bit (feeds the CRC)
    jmp x--, bitloop    side 0b10 [D]
    mov osr, crc        side 0b01         ; rising edge, SYNC low: parity bit
    out pins, 1         side 0b01 [2]     ; (D - 1)
    nop                 side 0b00 [D]     ; falling edge: parity sampled
.wrap
