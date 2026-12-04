.program eth_trigger
; Ethernet trigger: watches the receive pair and, when a frame's header
; matches, fires the transmitter (eth_tx on the other engine) at a fixed
; time after the frame ends, with no host involved. The reply is a frame the
; host staged in the packet RAM in advance. Written after the hardware was
; frozen (firmware only); the receive path is eth_rx's, cycle for cycle.
;
; Matching: SHIFT.CRC_IN feeds every received bit to the CRC unit for free,
; so after the first N bits of the frame (N - 1 pushed into the TX FIFO once
; at start; N = 112 is both MAC addresses and the EtherType) the CRC
; register holds a 16-bit signature of the header; the bits after it are
; not hashed. When the frame ends the signature is compared with Y, which
; the host sets to the signature of the header it wants. (A frame shorter
; than N bits leaves a partial signature, which does not match.)
;
; Timing: the reply's first preamble bit leaves a fixed number of clocks
; after the frame's last edge: the 4-tick idle timeout, the 9.6 us
; interframe gap that 10BASE-T requires (32 x 15 ticks), and eth_tx's start.
; Needs 50 MHz and CLKDIV 0, like eth_rx.
; Config: IN_BASE = JMP_PIN = RD, CRC_IN, CRCPOLY, CRC = 0, TIMEOUT 4,
; Y = the signature; no autopush (only the signature is kept).
.trap frame_end
    pull                          ; N - 1, once
    mov x, osr
    jmp hunt0
hunt1:
    wait any edge 0               ; the previous bit was 1
    jmp pin, data           [1]   ; 1, 1: end of the SFD
hunt0:
.wrap_target
    wait any edge 0               ; looking for a 1 bit
    jmp pin, hunt1          [1]
.wrap
data:
    wait any edge 0 timeout       ; mid-bit edge
    in pins, 1                    ; the bit, into the CRC as well
    jmp x--, data                 ; back 3 clocks after the edge
drain:                            ; the header is in: the CRC stops here
    wait any edge 0 timeout       ; ignore the rest of the frame, locked to
    jmp drain               [1]   ; the mid-bit edges (3 clocks after each)
frame_end:                        ; no edge for 4 ticks: the frame is over
    mov x, crc                    ; the header's signature
    mov crc, null                 ; ready for the next header
    skip x==y                     ; a match cancels the jump: answer
    jmp reload
    set x, 31
gap:
    jmp x--, gap            [14]  ; 480 ticks: the 9.6 us interframe gap
    set flag, 0                   ; fire: eth_tx sends the staged frame
reload:
    mov x, osr
    jmp hunt0
