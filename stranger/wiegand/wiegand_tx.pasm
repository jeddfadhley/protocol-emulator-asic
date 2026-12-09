; Wiegand transmitter (open collector), with both parity bits made on chip.
;
; D0 = SET_BASE, D1 = SET_BASE + 1 (GPIO pins 0-7, PIN_OUT = 0 on both):
; a released pin is pulled up (idle high); a bit is a low pulse on D0 (0)
; or D1 (1), made by driving PINDIRS.
;
; Frame: P_even, k data bits, k data bits, P_odd (2k + 2 bits; k = 12 for
; the 26-bit format, 16 for 34-bit). P_even makes the first half plus
; parity even, P_odd makes the second half plus parity odd.
;
; Host words per frame (TX FIFO):  k-1, half1, k-1, k-1, half2
; (halves MSB-aligned, sent MSB first). The parities come from the CRC unit
; used as a 1-bit CRC (CRCPOLY = 0x8000, SHIFT.CRC_OUT): every `out _, 1`
; xors its bit into CRC[15].
;
; Timing (ticks): pulse = PW + 2, bit period = PW + GAP + 4, frame end gap
; >= 16 * 32 ticks. CLKDIV 249 at 50 MHz: tick 5 us, pulse 55 us,
; period 225 us, end gap 2.6 ms.

.program wiegand_tx
.define PW  9
.define GAP 30
.define GAPL 29         ; GAP - 1: the loop jump is the missing tick

.wrap_target
    pull                    ; k-1
    out x, 16
    pull                    ; first half
    mov isr, osr            ; keep a copy for sending
    mov crc, null
scan:                       ; pre-scan the first half: CRC[15] = xor of its bits
    out null, 1
    jmp x--, scan
    mov y, crc              ; 0x8000 if odd -> P_even = 1
    jmp !y, pe0
    set pindirs, 2 [PW]     ; D1 low: 1
    jmp pe1
pe0:
    set pindirs, 1 [PW]     ; D0 low: 0
    nop
pe1:
    set pindirs, 0 [GAP]    ; release
    pull                    ; k-1
    out x, 16
    mov osr, isr            ; first half again, 16 bits available
half1:
    out y, 1
    jmp !y, z1
    set pindirs, 2 [PW]
    jmp e1
z1:
    set pindirs, 1 [PW]
    nop
e1:
    set pindirs, 0 [GAPL]
    jmp x--, half1
    pull                    ; k-1
    out x, 16
    pull                    ; second half
    mov crc, null
half2:
    out y, 1                ; also feeds the CRC
    jmp !y, z2
    set pindirs, 2 [PW]
    jmp e2
z2:
    set pindirs, 1 [PW]
    nop
e2:
    set pindirs, 0 [GAPL]
    jmp x--, half2
    mov y, ::crc            ; bit 0 = xor of the second half
    jmp !y, po1             ; even so far -> P_odd = 1
    set pindirs, 1 [PW]     ; P_odd = 0
    jmp po2
po1:
    set pindirs, 2 [PW]
    nop
po2:
    set pindirs, 0 [GAP]
    set x, 15
endgap:                     ; idle >= 512 ticks: the decoder ends the frame
    jmp x--, endgap [31]
.wrap
