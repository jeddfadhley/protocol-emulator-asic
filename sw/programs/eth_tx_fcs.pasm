.program eth_tx_fcs
; 10BASE-T Ethernet transmitter that computes the FCS on chip (v5 stage 2:
; CRC32 and CRC_FCS). Same line timing as eth_tx (50 MHz, CLKDIV 0, 5 ticks
; per bit, Manchester with a late mid-bit write), but the host sends only
; preamble + SFD + frame; the 32 FCS bits come from the CRC register.
;
; Every bit loaded with `out x, 1` passes through the CRC (CRC_OUT), exactly
; once and never a bit past the frame. The frame image starts with a CRC
; preset: the 32-bit value that the 64 preamble/SFD bits turn into
; 0xFFFFFFFF, so the CRC covers exactly the frame.
;
; v5 fetch pipeline (docs/isa.md 2.1a): a taken jump costs 2 ticks. Bit
; loop, t = ticks from the bit's first write: t0 first half from OSR bit 0
; (the bit is still in the OSR), t1 `out x, 1` (the bit into X and the
; CRC), t2 second half from X (late: pins at 2.5), t3-t4 `jmp y--` (taken,
; 2 ticks). The image packs 15 bits per word and repeats the next word's
; first bit in bit 15, with PULL_THRESH 15: after a word's 15th bit the OSR
; still shows the next bit (t0) and the next `out` autopulls and shifts out
; that same bit. The last bit's `jmp y--` is not taken (1 tick, Y becomes
; 0xFFFF) and the FCS starts at t5.
;
; The FCS is the complement of {V, H}, bit 31 first. With CRC_FCS, source
; CRC reads bitrev16(~V), so bit 0 of `crc` is the next FCS bit and bit 0 of
; `~crc` its inverse (V[15]). Feeding V[15] back into the CRC has feedback
; 0: the register shifts left by one, H[15] moving into V, so the next FCS
; bit is in place. `mov osr, ~crc` puts V[15] and V[14] in OSR bits 0 and 1,
; the feeds for two bits, so the FCS loop (a free .wrap loop) sends two bits
; in 10 ticks: first halves at t0/t5, second halves at t2/t7, feeds at t3
; and t9, X + Y (Y = 0xFFFF) counts the 16 pairs at t4, and the test at t8
; is taken (2 ticks) after the last pair, so TP_IDL starts at t10.
;
; Image (sw/pemu/eth.py tx_fcs_image): CRC preset V, CRC preset H, number of
; bits - 1, then the bits LSB first, 15 per word (bit 15 = the next word's
; bit 0). Config: OUT_RIGHT, AUTOPULL, PULL_THRESH 15, CRC_OUT, CRC32,
; CRC_FCS, CRCPOLY 0x04C1 and CRCPOLY_X 0x1DB7; TIMEOUT = link pulse tick - 2
; (as eth_tx: the period is (divider + 1) x (timeout + 2) + 8 ticks, see
; eth_tx_fcs_cfg), Y = link pulse divider (kept in ISR, which is unused).
.pipelined
.side_set 1 pindirs
.trap link_pulse
    mov isr, y              side 0   ; the link pulse divider
idle:
    wait 1 flag 0 timeout   side 0   ; host raises flag 0 when a frame is queued
    pull                    side 0   ; CRC preset, high half
    mov crc, osr            side 0
    mov crc, crc swap       side 0
    pull                    side 0   ; low half
    mov crc, osr            side 0
    mov crc, crc swap       side 0
    pull                    side 0   ; bit count - 1
    mov y, osr              side 0
    pull                    side 0   ; the first 15 bits
bit:
    mov pins, ~osr          side 1       ; t0: first half: inverted bit (2.5 ticks)
    out x, 1                side 1       ; t1: the bit into X (and the CRC)
    mov pins, x late        side 1       ; t2: second half, from 2.5 ticks
    jmp y--, bit            side 1       ; t3-t4: another bit follows
    set x, 16               side 1       ; t4: the last bit: 16 FCS bit pairs
.wrap_target
    mov pins, ~crc          side 1       ; t0: first half: the FCS bit inverted (V[15])
    mov osr, ~crc           side 1       ; t1: OSR bits 0, 1 = V[15], V[14]
    mov pins, crc late      side 1       ; t2: second half: the FCS bit
    out null, 1             side 1       ; t3: feedback 0: {V, H} shifts left one bit
    mov x, x + y            side 1       ; t4: one pair fewer (Y = 0xFFFF)
    mov pins, ~crc          side 1       ; t5: the next FCS bit, inverted
    nop                     side 1       ; t6
    mov pins, crc late      side 1       ; t7
    jmp !x, done            side 1       ; t8: the last pair (2 ticks)
    out null, 1             side 1       ; t9: feed V[15] (was V[14])
.wrap
done:
    set pins, 1             side 1 [14]  ; end of frame: 300 ns high (TP_IDL)
    mov y, isr              side 0       ; release the pair
    jmp idle                side 0
link_pulse:                              ; a wait timed out: no frame yet
    jmp y--, idle           side 0
    mov y, isr              side 0
    set pins, 1             side 0
    nop                     side 1 [4]   ; 100 ns normal link pulse (NLP)
    jmp idle                side 0
