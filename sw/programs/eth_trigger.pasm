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
; The configured wrap-bottom word is in a register, so both outcomes
; of the bit-count jump cost one tick. WAIT's trap word is also registered.
.pipelined
.trap frame_end
    pull                          ; N - 1, once
    mov x, osr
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
    jmp pin, hunt1                ; 2 clocks for either outcome
    jmp hunt0c                    ; four zeros: reacquire outside a valid preamble
.wrap_target
data:
    wait any edge 0 timeout       ; mid-bit edge
    in pins, 1                    ; the bit, into the CRC as well
    jmp x--, data                 ; back 3 clocks after the edge
drain:                            ; the header is in: the CRC stops here
    wait any edge 0 timeout       ; ignore the rest of the frame, locked to
    jmp drain               [1]   ; the mid-bit edges (3 clocks after each)
frame_end:                        ; five failed WAIT evaluations end the frame
    mov x, crc                    ; the header's signature
    mov crc, null                 ; ready for the next header
    jmp x!=y, reload              ; 2 ticks on match and mismatch
    set x, 31
gap:
    jmp x--, gap            [14]  ; 480 ticks: the 9.6 us interframe gap
    set flag, 0                   ; fire: eth_tx sends the staged frame
reload:
    mov x, osr
    jmp hunt0
.wrap
