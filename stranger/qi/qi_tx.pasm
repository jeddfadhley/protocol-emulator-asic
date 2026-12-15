.program qi_tx
; Qi receiver -> transmitter packet sender (2 kbit/s differential biphase,
; as sigrok's "qi" decoder reads it). Every bit starts with a transition;
; a 1 has a second transition at mid-bit. One half bit = H = 25 ticks (the delays below are
; written for H = 25):
;   CLKDIV = clk / (2000 * 2 * H) - 1      (H = 25: 499 at 50 MHz)
;
; Framing done here: 11-bit preamble of 1s, then per byte: start 0,
; 8 data bits LSB first, odd parity, stop 1; after the last byte the XOR
; checksum (computed on chip by the CRC unit), then one closing transition
; (so the last bit's second half is delimited) and an idle gap.
;
; Config: out_base = data pin, out_count = 1, out_right, pull_thresh = 8,
;         crc_out, crc_poly = 0x0100 (x^8 + 1: XOR of bytes, bit-reversed),
;         crc = 0. Host drives the pin low before starting.
; TX FIFO words: [7:0] byte, [9:8] what follows: 1 = another byte,
;         2 = this was the last byte (send the checksum next).
; Registers: ISR = line level (all 0s or all 1s), Y = parity, X = bit,
;            OSR count = bit counter, CRC = running XOR.
.wrap_target
    pull                            ; first byte of a packet (idle until then)
    set y, 10                       ; 11 preamble 1s
pre:
    mov isr, ~isr
    mov pins, isr       [23]       ; bit edge
    mov isr, ~isr
    mov pins, isr       [22]       ; mid-bit edge
    jmp y--, pre
byte:
    mov isr, ~isr
    mov pins, isr       [24]       ; start bit (0): edge, no mid edge
    mov y, ~null        [21]       ; odd parity accumulator = 1
bits:
    out x, 1                        ; data bit (LSB first), also fed to the CRC
    mov isr, ~isr
    mov pins, isr       [22]       ; bit edge
    jmp !x, zero
    mov isr, ~isr
    mov pins, isr       [20]       ; mid-bit edge for a 1
    mov y, ~y                       ; parity
next:
    jmp !osre, bits                 ; 8 bits (OSR count < 8)
    jmp parity
zero:
    nop                 [21]
    jmp next
parity:
    mov x, y
    mov isr, ~isr
    mov pins, isr       [22]       ; bit edge
    jmp !x, pzero
    mov isr, ~isr
    mov pins, isr       [22]       ; mid-bit edge for a 1
    jmp stop
pzero:
    nop                 [24]
stop:
    mov isr, ~isr
    mov pins, isr       [23]       ; stop bit (1): edge
    mov isr, ~isr
    mov pins, isr       [19]       ; mid-bit edge
    out x, 2                        ; what follows (not fed to the CRC: n = 2)
    jmp !x, endpkt                  ; 0: that was the checksum
    skip !xodd
    jmp more                        ; 1: another data byte
    mov osr, ::crc                  ; 2: checksum = bitrev of CRC[15:8]
    jmp byte
more:
    pull
    jmp byte
endpkt:
    mov isr, ~isr
    mov pins, isr                   ; closing edge: ends the stop bit's 2nd half
    mov crc, null                   ; fresh checksum for the next packet
    set x, 5
gap:
    jmp x--, gap        [31]        ; idle > 1.25 bit so the decoder resets
.wrap
