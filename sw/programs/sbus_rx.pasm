.program sbus_rx
; Futaba S.BUS receiver input (firmware-only, frozen v4 chip).
; S.BUS is inverted serial: the wire idles LOW, a start bit is HIGH and every
; data bit is inverted. 100 kbaud, 8 data bits LSB first, EVEN parity,
; 2 stop bits (low on the wire). A frame is 25 bytes (0x0F, 22 bytes of
; 16 x 11-bit channels, flags, 0x00) every 7 or 14 ms; the host unpacks it.
;
; One bit is 10 ticks: CLKDIV = 49 at 50 MHz (1 us ticks, exactly 100 kbaud).
; Each byte is sampled mid-bit from the start-bit edge.
; Parity is checked on the chip with the CRC unit as a 1-bit CRC
; (CRCPOLY = 0x8000): CRC bit 15 becomes the XOR of the bits fed in.
; Inverted wire bits of a byte with even parity have an odd count of ones.
;
; One word is pushed per byte (true polarity, after inverting back):
;   [7:0]  data byte
;   [8]    the parity bit as received
;   [9]    parity error (computed on the chip)
;   [10]   frame start: the line was idle for TIMEOUT ticks before this byte
;   [11]   first stop bit, [12] second stop bit (both 1 when the framing is right)
; Pins: SBUS signal = in_base = jmp_pin (a ui_in pin, no external inverter).
; Config: in_right, crc_in, CRCPOLY = 0x8000, TIMEOUT = gap length in ticks
;   (300 = 2.5 bytes, far shorter than the 4 ms between frames),
;   Y = 1. Use an RX DMA into the packet RAM so no byte is dropped.
.trap gap
.wrap_target
start:
    wait 1 pin 0 timeout        ; start bit (high on the wire); trap on a long idle
    mov crc, null       [6]
    set x, 7            [5]     ; first sample 15 ticks after the edge
bits:
    in pins, 1                  ; data bit (inverted), also into the parity CRC
    jmp x--, bits       [8]     ; 10 ticks per bit
    in pins, 1                  ; parity bit: CRC bit 15 = 1 if the parity is right
    mov x, ::crc                ; X = 1: parity right, 0: parity error
    in x, 1                     ; (inverted below: 1 = parity error)
    in y, 1                     ; Y = 0 after a gap (inverted: 1 = frame start)
    set y, 1            [5]
    in pins, 1          [9]     ; first stop bit
    in pins, 1                  ; second stop bit
    mov isr, ~isr               ; back to true polarity (13 bits at the top)
    in null, 3                  ; right-align: bit 0 = data bit 0
    push noblock
    wait 0 pin 0                ; a stuck-high line must go idle first
.wrap
gap:
    set y, 0                    ; the next byte starts a frame
    wait 1 pin 0                ; same timing as `start`
    mov crc, null       [6]
    set x, 7            [4]
    jmp bits
