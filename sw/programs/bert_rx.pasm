.program bert_rx
; Bit-error-rate tester (BERT) receiver: checks every received bit of a
; PRBS and pushes the TIME of every mismatch. Written after the hardware was
; frozen (firmware only); `prbs_tx` is the generator.
;
; Self-synchronising: the checker holds no generator of its own. The PRBS
; obeys s[n] = s[n-6] ^ s[n-7] (PRBS-7; PRBS-15: s[n-14] ^ s[n-15]), so the
; syndrome  r[n] ^ r[n-6] ^ r[n-7]  of the received bits is 0 on a clean
; link. The ISR holds the last 16 received bits; the CRC unit is the XOR:
; with CRCPOLY = 0x8000 and CRC loaded with the history shifted so that
; bit 15 = r[n-7] and bit 14 = r[n-6], `in pins, 1` (CRC_IN) samples r[n]
; and leaves  CRC[15] = r[n-6] ^ r[n-7] ^ r[n]  (fb = CRC[15] ^ r[n], then
; CRC = CRC << 1 ^ 0x8000 if fb). So it locks onto any PRBS-7 stream after
; 7 bits, from any phase, with no seed and no handshake.
; One flipped bit n shows as three syndromes (n, n+6, n+7); the host
; recovers the exact error positions with E[n] = s[n] ^ E[n-6] ^ E[n-7]
; (pemu.more.bert.decode_full, which also solves for errors in the first
; 7 bits, whose own syndromes see an empty history and are ignored).
; A dead line (all zeros) also satisfies the recurrence: the host reads
; the ISR (16 equal bits never occur in a PRBS-7/15) to catch it.
;
; Bit timing: it waits for the first edge of the stream, then samples each
; bit 6 ticks after the bit's start (mid-bit; a bit is 11 ticks), whatever
; the wire delay. Both ends must run 11 ticks per bit at the same CLKDIV.
; Every path takes the same 11 ticks (`skip`, no branches).
;
; Output: word 0 = TIME at the start; then the TIME of each syndrome,
; bit n -> start + 9 + 11 n (mod 65536). Use an RX DMA ring into the packet
; RAM; with the FIFO full a report is dropped (RX_OVERFLOW, which the host
; checks); the timing never slips. No clock recovery: the sender must be
; frequency-locked or within a few tens of ppm (see bert.py).
; Config: in_base = the input pin, crc_in, crc_poly = 0x8000, no autopush.
; PRBS-15: SHIFT = 1. An inverted PRBS (O.150): `mov x, ~crc` (bert.py).
.define SHIFT 9                 ; 16 - 7: puts r[n-7] at bit 15
    wait any edge 0             ; the stream's first transition, at tick E
    mov isr, time               ; E+1: the start mark
    push noblock
.wrap_target
    mov osr, isr                ; 1  history: ISR bit j = r[n-1-j]
    out null, SHIFT             ; 2  OSR bit 15 = r[n-7], bit 14 = r[n-6]
    mov crc, osr                ; 3
    in pins, 1                  ; 4  sample r[n] (mid-bit); CRC[15] = syndrome
    mov x, crc                  ; 5  X bit 15 = syndrome
    mov y, isr                  ; 6  keep the history across a push
    skip !xneg                  ; 7
    mov isr, time               ; 8  error: TIME of this bit
    skip !xneg                  ; 9
    push noblock                ; 10 error: report it
    mov isr, y                  ; 11 history back
.wrap
