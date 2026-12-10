.program qi_tx
; Qi (receiver -> charger) packet transmitter: differential bi-phase at
; 2 kbit/s. Every bit starts with a transition; a 1 has a second transition
; at mid-bit. Each byte is 11 bits: start 0, 8 data bits LSB first, odd
; parity, stop 1. A packet is a preamble of 12 ones, the header and message
; bytes, and an XOR checksum byte that this firmware computes itself (CRC
; unit as an 8-bit rotate-and-XOR register: CRCPOLY = 0x0100, x^8 + 1).
;
; Timing: one bit = 10 ticks. Every bit's start edge is the 2nd tick of
; its 10-tick frame and its mid edge the 7th, so every half bit is exactly
; 5 ticks. CLKDIV = clk / 20000 - 1 (2 kbit/s).
;
; Config: out_base = Qi pin, out_count = 1, out_right, pull_thresh = 8,
; crc_out, crc_poly = 0x0100. The pin idles low; ISR holds the line level
; (restart makes it 0).
;
; Host: one TX FIFO word per packet byte (header first, no checksum):
; bits 7:0 the byte, bit 8 = 1 on the last byte of the packet, upper bits 0.
; Keep the FIFO fed (one word per 5.5 ms is enough): a packet's bytes must
; follow without a gap.
;
; Flag 0 is used internally (set while the checksum byte is on the wire).

idle:
    pull block                  ; first byte of a packet
    mov crc, null               ; checksum := 0
    set y, 11                   ; 12 preamble ones
pre:                            ; ---- preamble bit (1)
    mov isr, ~isr               ; 0
    mov pins, isr               ; 1  start edge
    nop                  [3]    ; 2-5
    mov pins, ~isr              ; 6  mid edge
    mov isr, ~isr        [1]    ; 7-8
    jmp y--, pre                ; 9
byte:                           ; ---- start bit (0)
    mov isr, ~isr               ; 0
    mov pins, isr               ; 1  start edge
    set y, 1                    ; 2  parity seed: odd parity = 1 ^ sum
    nop                  [6]    ; 3-9
bitloop:                        ; ---- data bit, LSB first (8 times)
    mov isr, ~isr               ; 0
    mov pins, isr               ; 1  start edge
    out x, 1                    ; 2  the bit (also fed to the checksum)
    skip !xodd                  ; 3
    mov y, ~y                   ; 4  parity
    skip !xodd                  ; 5
    mov pins, ~isr              ; 6  mid edge, 1s only
    skip !xodd                  ; 7
    mov isr, ~isr               ; 8
    jmp !osre, bitloop          ; 9  until 8 bits are out (PULL_THRESH = 8)
                                ; ---- parity bit
    mov isr, ~isr               ; 0
    mov pins, isr               ; 1  start edge
    mov x, y             [2]    ; 2-4
    skip !xodd                  ; 5
    mov pins, ~isr              ; 6  mid edge if parity = 1
    skip !xodd                  ; 7
    mov isr, ~isr               ; 8
    mov x, osr                  ; 9  X = what is left of the word: the last-byte flag
                                ; ---- stop bit (1)
    mov isr, ~isr               ; 0
    mov pins, isr               ; 1  start edge
    skip !flag 0                ; 2  was this the checksum byte?
    jmp endp                    ; 3
    jmp !x, more                ; 4
    mov osr, ::crc              ; 5  last data byte: the checksum is next
    mov pins, ~isr              ; 6  mid edge
    mov isr, ~isr               ; 7
    set flag, 0                 ; 8
    jmp byte                    ; 9
more:
    nop                         ; 5
    mov pins, ~isr              ; 6  mid edge
    mov isr, ~isr               ; 7
    pull block                  ; 8  next byte (the host keeps the FIFO fed)
    jmp byte                    ; 9
endp:
    clr flag, 0          [1]    ; 4-5
    mov pins, ~isr              ; 6  mid edge
    mov isr, ~isr        [2]    ; 7-9
    mov isr, ~isr               ; 0
    mov pins, isr               ; 1  closing edge: ends the stop bit
    set y, 7                    ; then at least 256 ticks (25 bits) of silence
gap:
    jmp y--, gap         [31]
    jmp idle
