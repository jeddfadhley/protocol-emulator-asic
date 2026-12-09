.program eth_tx_fcs
; 60 MHz, CLKDIV 0. Three clocks per Manchester half, both writes early.
; Host image, pin assignments and CRC setup match the 50 MHz program.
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
    mov pins, ~x            side 1 [1]   ; first half: inverted bit (3 ticks)
    jmp y--, more           side 1       ; another bit follows
    mov pins, x             side 1       ; the last bit's second half
    set y, 31               side 1 [1]
fcs:
    mov pins, ~crc          side 1 [1]   ; first half: the FCS bit inverted (V[15])
    mov osr, ~crc           side 1       ; OSR bit 0 = V[15]
    mov pins, crc           side 1       ; second half: the FCS bit, from 3 ticks
    out null, 1             side 1       ; feedback 0: {V, H} shifts left one bit
    jmp y--, fcs            side 1
    set pins, 1             side 1 [15]
    nop                     side 1 [1]   ; end of frame: 300 ns high (TP_IDL)
    set y, 31               side 0       ; release TD, enforce IFG for queued frames
gap:
    nop                     side 0 [15]
    jmp y--, gap            side 0 [1]   ; 32 x (16 + 2) = 576 clocks
    mov y, isr              side 0       ; restore the NLP divider
    jmp idle                side 0
more:
    mov pins, x             side 1       ; second half: the bit, from 3 ticks
    out x, 1                side 1       ; next bit (into the CRC)
    jmp bit                 side 1
link_pulse:                              ; a wait timed out: no frame yet
    jmp y--, idle           side 0
    mov y, isr              side 0
    set pins, 1             side 0
    nop                     side 1 [5]   ; 100 ns normal link pulse (NLP)
    jmp idle                side 0
