.program eth_trigger
; Ethernet trigger: watches the receive pair and, when a frame's header
; matches, fires the staged transmitter on the other engine at a fixed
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
; Use eth_tx_trigger on engine 0 at 60 MHz: a match sets flag 7 to park TX
; before fire, allowing an in-flight NLP to finish during the gap.
; At CLKDIV 0 the gap loop takes 480/576 clocks at 50/60 MHz (9.6 us).
; Relative to the sender's scheduled end of TP_IDL the aligned pre-armed
; reply starts at +485/+578 clocks. See docs/ethernet.md for the endpoints.
; Config: IN_BASE = JMP_PIN = RD, CRC_IN, CRCPOLY, CRC = 0, TIMEOUT 4,
; Y = the signature; no autopush (only the signature is kept).
; Defaults below describe 50 MHz. At 60 MHz re-arm at +4 on all paths.
.define HUNT_DELAY 1
.define DATA_DELAY 0
.define GAP_DELAY 14
.define ARM_TX 0xA042             ; nop at 50 MHz; set flag, 7 at 60 MHz
.trap frame_end
    pull                          ; N - 1, once
    mov x, osr
    jmp hunt0
hunt1:
    wait any edge 0               ; the previous bit was 1
    jmp pin, data           [HUNT_DELAY]  ; 1, 1: end of the SFD
hunt0:
.wrap_target
    wait any edge 0               ; looking for a 1 bit
    jmp pin, hunt1          [HUNT_DELAY]
.wrap
data:
    wait any edge 0 timeout       ; mid-bit edge
    in pins, 1                    ; the bit, into the CRC as well
    jmp x--, data           [DATA_DELAY]   ; same re-arm time as hunt/drain
drain:                            ; the header is in: the CRC stops here
    wait any edge 0 timeout       ; ignore the rest of the frame, locked to
    jmp drain               [HUNT_DELAY]  ; the mid-bit edges
frame_end:                        ; no edge for 4 ticks: the frame is over
    mov x, crc                    ; the header's signature
    mov crc, null                 ; ready for the next header
    jmp x!=y, reload              ; only a matched header reserves TX
    .word ARM_TX                  ; matched path still takes two decision slots
    set x, 31
gap:
    jmp x--, gap            [GAP_DELAY]  ; 32 x (1 + GAP_DELAY) ticks
    set flag, 0                   ; fire: eth_tx sends the staged frame
reload:
    mov x, osr
    jmp hunt0
