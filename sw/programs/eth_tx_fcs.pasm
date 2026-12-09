.program eth_tx_fcs
; 50 MHz FPGA variant. For the demo board see 60mhz/eth_tx_fcs.pasm.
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
; link pulse tick, Y = link pulse divider (kept in ISR, which is unused).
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
    out y, 16               side 0
    out x, 1                side 0   ; first bit
bit:
    mov pins, ~x            side 1       ; first half: inverted bit (2.5 ticks)
    jmp y--, more           side 1       ; another bit follows
    mov pins, x late        side 1       ; the last bit's second half
    set y, 31               side 1 [1]
fcs:
    mov pins, ~crc          side 1       ; first half: the FCS bit inverted (V[15])
    mov osr, ~crc           side 1       ; OSR bit 0 = V[15]
    mov pins, crc late      side 1       ; second half: the FCS bit, from 2.5 ticks
    out null, 1             side 1       ; feedback 0: {V, H} shifts left one bit
    jmp y--, fcs            side 1
    set pins, 1             side 1 [14]  ; end of frame: 300 ns high (TP_IDL)
    mov y, isr              side 0       ; release the pair
    jmp idle                side 0
more:
    mov pins, x late        side 1       ; second half: the bit, from 2.5 ticks
    out x, 1                side 1       ; next bit (into the CRC)
    jmp bit                 side 1
link_pulse:                              ; a wait timed out: no frame yet
    jmp y--, idle           side 0
    mov y, isr              side 0
    set pins, 1             side 0
    nop                     side 1 [4]   ; 100 ns normal link pulse (NLP)
    jmp idle                side 0
