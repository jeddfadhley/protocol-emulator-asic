.program eth_rx_fcs
; 10BASE-T Ethernet receiver that checks the FCS on chip (v5 stage 2). The
; line decoding is eth_rx's; every data bit also enters the 32-bit CRC
; (CRC_IN, CRC32, preset all ones). After a good frame, FCS included, the
; register holds the CRC-32 residue 0xC704DD7B.
;
; The check needs both halves as constants: Y holds 0xC704 (the host sets
; it) and OSR 0xDD7B (the host pushes it into the TX FIFO once; this engine
; never transmits). The buffer size comes from Y as well: X = ~Y = 0x38FB,
; 14,588 bits, more than a maximum frame (12,144 bits with the FCS).
;
; After each frame: the partial last word, the number of unused bits (as
; eth_rx), then a status word, 0 = FCS good, 1 = bad; flag 1 is raised.
; Config: IN_BASE = JMP_PIN = RD, IN_RIGHT, AUTOPUSH (16), CRC_IN, CRC32,
; CRCPOLY 0x04C1, CRCPOLY_X 0x1DB7, TIMEOUT 4, Y = 0xC704.
; The configured wrap-bottom word is in a register, so both outcomes
; of the bit-count jump cost one tick. WAIT's trap word is also registered.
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
    jmp pin, hunt1                ; 2 clocks for either outcome
    jmp hunt0c                    ; four zeros: reacquire outside a valid preamble
.wrap_target
data:
    wait any edge 0 timeout       ; mid-bit edge
    in pins, 1                    ; the bit (and into the CRC)
    jmp x--, data                 ; back 3 clocks after the edge
drain:
    wait any edge 0 timeout       ; buffer full: skip to the end of the frame
    jmp drain               [1]
frame_end:
    push                          ; partial last word
    in x, 16                      ; unused bit count (autopush)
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
    mov x, ~y                     ; the buffer size in bits - 1
    jmp hunt0
.wrap
