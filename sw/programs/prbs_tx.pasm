.program prbs_tx
; Pseudo-random bit sequence (PRBS) generator: the transmit half of a
; bit-error-rate tester (BERT). Written after the hardware was frozen
; (firmware only); `bert_rx` is the checker.
;
; The CRC unit is the generator. With SHIFT.CRC_IN set, `in null, 1` steps
; it as a free-running Galois LFSR (input bit 0), and CRC bit 15 is the next
; output bit. For the standard PRBS-7 (s[n] = s[n-6] ^ s[n-7], the sequence
; usually written x^7 + x^6 + 1: the PRBS7 of OIF-CEI test patterns and FPGA
; transceiver pattern generators), the Galois form uses the reciprocal
; polynomial x^7 + x + 1: CRCPOLY = 0x0600 and CRC = seed << 9 (any
; non-zero 7-bit seed). For PRBS-15 (ITU-T O.150, s[n] = s[n-14] ^ s[n-15]):
; CRCPOLY = 0x0006, CRC = seed << 1; O.150 also inverts the output:
; replace `crc` with `~crc` below (pemu.more.bert does).
;
; One bit is exactly 11 ticks (1 + 9 + 1) whatever the data: no branch, so
; every possible edge instant is fixed by the program. 11 ticks matches `bert_rx`; at 50 MHz, CLKDIV 0
; gives 4.545 Mbit/s and the bit rate is 50 MHz / (11 x (CLKDIV + 1)).
; Config: out_base = the output pin, out_count 1, shift left (MSB first),
; crc_in, crc_poly, crc_init as above. No host traffic once started.
.define DELAY 8                 ; 11 ticks per bit
.wrap_target
    mov osr, crc                ; OSR bit 15 = the next bit
    out pins, 1         [DELAY] ; drive it: 1 + DELAY ticks
    in null, 1                  ; step the LFSR (CRC_IN, input 0)
.wrap
