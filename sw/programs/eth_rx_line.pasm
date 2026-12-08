.program eth_rx_line
; 10BASE-T receiver using the line helper (v5 stage 5): Manchester decoding
; and clock recovery in pe_line, the FCS checked on chip (stage 2). Three
; instructions per 5-clock bit; eth_rx needs every clock of the bit.
;
; Pins (with LINECFG.EN): IN_BASE = 12 (RX_BIT, RX_CLK), JMP_PIN = 12
; (RX_BIT). An event at GPIO14 marks the end of the frame. LINECFG: RX_PIN = RD, EN, Manchester; BITINC 13107, SAMPLE 0xC0.
; Config: IN_RIGHT, AUTOPUSH (16), CRC_IN, CRC32, CRCPOLY 0x04C1,
; CRCPOLY_X 0x1DB7, TIMEOUT 0 (an RX_EVT immediately traps), Y = 0xC704, the
; residue's high half; the host pushes 0xDD7B, its low half, once.
;
; Per frame: the bits after the SFD, LSB first, 16 per word (an odd last
; byte is followed by 0xFF), then a status word: [15:8] 0xFF when the byte
; count is even, 0 when odd; [0] 1 when the FCS is bad. Flag 1 is raised.
;
; The helper holds RX_BIT and RX_EVT until RX_CLK toggles again. Keep
; the expected clock polarity in the program. A level wait recognizes the
; new bit even when a jump's refill overlaps the edge. In the alternating
; preamble each hunt path takes at most four clocks between level waits;
; two equal data bits (11) end the SFD. X marks whether a frame has started.
.pipelined
.trap event
    pull                          ; OSR = 0xDD7B
    jmp preset
hunt:
    wait 0 pin 1                  ; establish the phase of RX_CLK
    jmp seek_pos
one_neg:                          ; previous bit was one, next CLK is low
    wait 0 pin 1
    wait 0 gpio 14 timeout
    jmp pin, start_pos            ; second one: first data bit has CLK high
seek_pos:
    wait 1 pin 1
    wait 0 gpio 14 timeout
    jmp pin, one_neg
    jmp seek_neg
one_pos:
    wait 1 pin 1
    wait 0 gpio 14 timeout
    jmp pin, start_neg            ; second one: first data bit has CLK low
seek_neg:
    wait 0 pin 1
    wait 0 gpio 14 timeout
    jmp pin, one_pos
    jmp seek_pos
start_neg:
    set x, 1
    wait 0 pin 1
    wait 0 gpio 14 timeout
    in pins, 1
    jmp data                      ; cached WRAP_BOTTOM
start_pos:
    set x, 1
.wrap_target
data:
    wait 1 pin 1
    wait 0 gpio 14 timeout
    in pins, 1
    wait 0 pin 1
    wait 0 gpio 14 timeout
    in pins, 1
.wrap
event:
    jmp !x, hunt                  ; ignore idle and preamble violations
frame_end:
    mov x, crc                    ; FCS: residue high half == Y?
    jmp x!=y, fcs_bad
    mov crc, crc swap
    mov x, ~crc                   ; low half: ~H + 0xDD7B = 0xFFFF exactly
    mov x, x + osr                ; when H == 0xDD7B
    mov x, ~x
    jmp !x, fcs_ok
fcs_bad:
    set x, 1
fcs_ok:
    mov crc, x                    ; keep the FCS bit (the CRC is free now)
    mov x, ~null                  ; an odd byte count leaves 8 bits in ISR:
    in x, 8                       ; fill that word with ones (autopush)
    mov x, isr                    ; 0 if it pushed (odd), 0xFF00 if not
    mov isr, null                 ; drop the fill bits of an even frame
    mov x, x + crc                ; status: [15:8] 0xFF = even, [0] FCS bad
    in x, 16                      ; (autopush)
    set flag, 1
preset:
    mov crc, ~null                ; CRC-32 preset, all ones
    mov crc, crc swap
    mov crc, ~null
    set x, 0                      ; hunting, so ignore idle RX_EVTs
    jmp hunt
