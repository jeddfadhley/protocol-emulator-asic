.program eth_rx_line
; 10BASE-T receiver using the line helper (v5 stage 5): Manchester decoding
; and clock recovery in pe_line, the FCS checked on chip (stage 2). Three
; instructions per recovered bit, independent of the core clock.
;
; Pins (with LINECFG.EN): IN_BASE = 12 (RX_BIT, RX_CLK), JMP_PIN = 14
; (RX_EVT: a code violation, i.e. the line stopped toggling: the end of the
; frame). LINECFG: RX_PIN = RD, EN, Manchester; SAMPLE 0xC0.
; BITINC = round(65536 * 10 Mbit/s / core Hz): 13107/10923/9930 at 50/60/66 MHz.
; Config: IN_RIGHT, AUTOPUSH (16), CRC_IN, CRC32, CRCPOLY 0x04C1,
; CRCPOLY_X 0x1DB7, TIMEOUT 0 (a TRAP is "the bit was 0"), Y = 0xC704, the
; residue's high half; the host pushes 0xDD7B, its low half, once.
;
; Per frame: the bits after the SFD, LSB first, 16 per word (an odd last
; byte is followed by 0xFF), then a status word: [15:8] 0xFF when the byte
; count is even, 0 when odd; [0] 1 when the FCS is bad. Flag 1 is raised.
.trap hunt
    pull                          ; OSR = 0xDD7B
    jmp preset
hunt:                             ; also the TRAP target: a 0 restarts the search
    wait any edge 1               ; a bit or an event
    jmp pin, hunt                 ; event: idle line
    wait 1 pin 0 timeout          ; a 0 traps back to hunt
    wait any edge 1
    jmp pin, hunt
    wait 1 pin 0 timeout          ; 1, 1: the end of the SFD
.wrap_target
data:
    wait any edge 1
    jmp pin, frame_end
    in pins, 1                    ; the bit (and into the CRC)
.wrap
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
    jmp hunt
