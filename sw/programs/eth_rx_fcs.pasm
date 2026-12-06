.program eth_rx_fcs
; 10BASE-T Ethernet receiver that checks the FCS on chip (v5 stage 2). The
; line decoding is eth_rx's; every data bit also enters the 32-bit CRC
; (CRC_IN, CRC32, preset all ones). After a good frame, FCS included, the
; register holds the CRC-32 residue 0xC704DD7B.
;
; The check needs both halves as constants: Y holds 0xC704 (the host sets
; it) and OSR 0xDD7B (the host pushes it into the TX FIFO once; this engine
; never transmits).
;
; v5 fetch pipeline (docs/isa.md 2.1a): as eth_rx, the data loop is a free
; .wrap loop over two bits (a counting jump would make a bit 4 clocks), the
; "0 after 0" hunting path is unrolled, and TIMEOUT 6 lets the drain re-lock
; after the full-buffer jump, which lands a clock late. With no register
; left for a step of -2, X counts bit pairs by adding OSR (0xDD7B, odd, so
; every count is a different X): it starts at ~(2 Y) x 2 = 0xE3EE and
; reaches 0 after 8,854 pairs, 17,708 bits (more than a maximum frame,
; 12,144 bits with the FCS). eth.rx_fcs_decode turns X back into bits.
;
; After each frame: the partial last word, X, then a status word, 0 = FCS
; good, 1 = bad; flag 1 is raised. Bits are counted in pairs: a frame that
; ends after an odd number of bits (never a valid frame) is reported one bit
; longer. Config: IN_BASE = JMP_PIN = RD, IN_RIGHT, AUTOPUSH (16), CRC_IN,
; CRC32, CRCPOLY 0x04C1, CRCPOLY_X 0x1DB7, TIMEOUT 6, Y = 0xC704.
.pipelined
.trap frame_end
    pull                          ; OSR = 0xDD7B, the residue's low half
    jmp preset
hunt1:
    wait any edge 0               ; the previous bit was 1
    jmp pin, data           [1]   ; 1, 1: end of the SFD
hunt0:                            ; (a 0 falls through to here)
    wait any edge 0               ; looking for a 1 bit
    jmp pin, hunt1          [1]
    wait any edge 0               ; 0, 0: the same, unrolled
    jmp pin, hunt1          [1]
hunt0c:
    wait any edge 0
    jmp pin, hunt1                ; (taken: 2 ticks, as with [1])
    jmp hunt0c                    ; 0, 0, 0, 0: re-waits a clock late
data:
.wrap_target
    wait any edge 0 timeout       ; mid-bit edge
    in pins, 1                    ; the bit (and into the CRC)
    mov x, x + osr                ; two more bits
    wait any edge 0 timeout       ; 3 clocks after the edge
    in pins, 1
    jmp !x, drain                 ; buffer full (otherwise falls through, free)
.wrap
drain:
    wait any edge 0 timeout       ; buffer full: skip to the end of the frame
    jmp drain               [1]
frame_end:
    push                          ; partial last word
    in x, 16                      ; the pair count, coded (autopush)
    mov x, crc                    ; residue high half == Y?
    jmp x!=y, bad
    mov crc, crc swap
    mov x, ~crc                   ; low half: ~H + 0xDD7B = 0xFFFF exactly
    mov x, x + osr                ; when H == 0xDD7B
    mov x, ~x
    jmp !x, report                ; X = 0: good
bad:
    set x, 1
report:
    in x, 16                      ; FCS status (autopush)
    set flag, 1
preset:
    mov crc, ~null                ; all ones for the next frame
    mov crc, crc swap
    mov crc, ~null
    mov x, y                      ; X = ~(2 Y) x 2 = 0xE3EE: 8,854 pairs
    mov x, x + y                  ; to go (see above)
    mov x, ~x
    mov x, x + x
    jmp hunt0
