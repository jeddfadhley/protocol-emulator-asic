.program eth_tx_fcs
; 10BASE-T Ethernet transmitter that computes the FCS on chip (v5 stage 2:
; CRC32 and CRC_FCS). Same line timing as eth_tx (50 MHz, CLKDIV 0, 5 ticks
; per bit, Manchester with a late mid-bit write), but the host sends only
; preamble + SFD + frame; the 32 FCS bits come from the CRC register.
;
; Every bit loaded with `out x, 1` passes through the CRC (CRC_OUT). The
; frame image starts with a CRC preset: the 32-bit value that the 64
; preamble/SFD bits turn into 0xFFFFFFFF, so the CRC covers exactly the
; frame. The data loop decides one tick early whether another bit follows,
; so it never fetches a bit past the frame (eth_tx does, harmlessly; here
; it would enter the CRC).
;
; The FCS is the complement of {V, H}, bit 31 first. With CRC_FCS, source
; CRC reads bitrev16(~V), so bit 0 of `crc` is the next FCS bit and bit 0 of
; `~crc` its inverse (V[15]). Feeding V[15] back into the CRC (`out null, 1`
; from `mov osr, ~crc`) has feedback 0: the register shifts left by one,
; H[15] moving into V, so the next FCS bit is in place. 32 of these send the
; whole FCS in the same 5-tick cadence.
;
; Image (sw/pemu/eth.py tx_fcs_image): CRC preset V, CRC preset H, number of
; bits - 1, then the bits LSB first. Config: OUT_RIGHT, AUTOPULL (16),
; CRC_OUT, CRC32, CRC_FCS, CRCPOLY 0x04C1 and CRCPOLY_X 0x1DB7; TIMEOUT =
; requested link timer minus one, Y = link pulse divider (kept in ISR, which is unused).
.side_set 1 pindirs
.trap link_pulse
    mov isr, y              side 0   ; the link pulse divider
    set pins, 1             side 0   ; TP_IDL leaves the pair positive between frames
idle:
    wait 1 flag 0 timeout   side 0   ; host raises flag 0 when a frame is queued
    pull                    side 0   ; CRC preset, high half
    mov crc, osr            side 0
    mov crc, crc swap       side 0
    pull                    side 0   ; low half
    mov crc, osr            side 0
    mov crc, crc swap       side 0
    pull                    side 0   ; bit count - 1
    out y, 16               side 0
    out x, 1                side 0   ; first bit
    jmp bit                 side 0
; The t1 jump to WRAP_BOTTOM takes one tick on either outcome.
.wrap_target
more:
    mov pins, x late        side 1       ; previous bit, t2.5
    out x, 1                side 1 [1]   ; t3-4: next bit (into CRC)
bit:
    mov pins, ~x            side 1       ; t0
    jmp y--, more           side 1       ; t1
    mov pins, x late        side 1       ; last data bit, t2.5
    set x, 15               side 1 [1]   ; 16 pairs of FCS bits
pair:
    mov pins, ~crc          side 1       ; first bit, t0
    mov osr, ~crc           side 1       ; both feedback bits
    mov pins, crc late      side 1
    out null, 1             side 1       ; shift CRC
    mov y, crc              side 1       ; save second bit before its shift
    mov pins, ~y            side 1       ; second bit, t5
    out null, 1             side 1
    mov pins, y late        side 1
    jmp x--, pair           side 1 [1]   ; t8-9 on both paths
    set pins, 1             side 1 [14]  ; end of frame: 300 ns high (TP_IDL)
    mov y, isr              side 0       ; release the pair
    jmp idle                side 0 [1]
link_pulse:                              ; a wait timed out: no frame yet
    jmp y--, idle           side 0 [1]
    mov y, isr              side 0
    nop                     side 1 [4]   ; 100 ns normal link pulse (NLP)
    jmp idle                side 0 [1]
