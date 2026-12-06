.program eth_trigger
; Ethernet trigger: watches the receive pair and, when a frame's header
; matches, fires the transmitter (eth_tx on the other engine) at a fixed
; time after the frame ends, with no host involved. The reply is a frame the
; host staged in the packet RAM in advance. Written after the hardware was
; frozen (firmware only); the receive path is eth_rx's, cycle for cycle.
;
; Matching: SHIFT.CRC_IN feeds every received bit to the CRC unit for free,
; so after the first N bits of the frame (N - 1 pushed into the TX FIFO once
; at start; N = 112 is both MAC addresses and the EtherType; N must be even)
; the CRC register holds a 16-bit signature of the header; the bits after it
; are not hashed. When the frame ends the signature is compared with the
; one the host wants (set in Y; the program keeps it in the CRC's low half
; H, which a 16-bit CRC never touches). A frame shorter than N bits leaves a
; partial signature, which does not match.
;
; v5 fetch pipeline (docs/isa.md 2.1a): the receive path is eth_rx's (a
; free .wrap loop over two bits, X + Y with Y = 0xFFFE counting them, the
; "0 after 0" hunting path unrolled, TIMEOUT 6 so the drain re-locks after
; the jump that ends the header, which lands a clock late).
;
; Timing: the reply's first preamble bit leaves 485 clocks after the
; frame's last mid-bit edge, as in v4: the 6-tick idle timeout and the
; trap, the compare, 473 ticks of wait (more than the 9.6 us interframe gap
; that 10BASE-T requires, counted from the frame's end), and eth_tx's start.
; Needs 50 MHz and CLKDIV 0, like eth_rx.
; Config: IN_BASE = JMP_PIN = RD, CRC_IN, CRCPOLY, CRC = 0, TIMEOUT 6,
; Y = the signature; no autopush (only the signature is kept).
.pipelined
.trap frame_end
    pull                          ; N - 1, once
    mov crc, y                    ; the signature wanted...
    mov crc, crc swap             ; ...kept in the CRC's low half H (CRC32 is
    mov crc, null                 ; off, so the bits never reach H); V = 0
    set y, 1
    mov y, ~y                     ; Y = 0xFFFE: X + Y counts two bits
reload:
    mov x, ~y                     ; X = N: 1 + (N - 1)
    mov x, x + osr
    jmp hunt0
hunt1:
    wait any edge 0               ; the previous bit was 1
    jmp pin, data           [1]   ; 1, 1: end of the SFD
hunt0:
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
    in pins, 1                    ; the bit, into the CRC as well
    mov x, x + y                  ; two more bits
    wait any edge 0 timeout       ; 3 clocks after the edge
    in pins, 1
    jmp !x, drain                 ; the header is in (else falls through, free)
.wrap
drain:                            ; the CRC stops here
    wait any edge 0 timeout       ; ignore the rest of the frame, locked to
    jmp drain               [1]   ; the mid-bit edges (3 clocks after each)
frame_end:                        ; no edge for 7 ticks: the frame is over
    mov x, crc                    ; the header's signature
    mov crc, crc swap             ; V = the one wanted, H = the header's
    mov x, ~x
    mov x, x + crc                ; wanted - got - 1: 0xFFFF on a match
    mov crc, crc swap
    mov crc, null                 ; ready for the next header
    mov x, ~x
    jmp !x, answer                ; a match: answer
    jmp reload
answer:
    set x, 30               [7]   ; 8 + 31 x 15 = 473 ticks: with the 12 from
gap:                              ; the last edge to here, 485 (9.7 us): more
    jmp x--, gap            [14]  ; than the 9.6 us interframe gap
    set flag, 0                   ; fire: eth_tx sends the staged frame
    jmp reload
