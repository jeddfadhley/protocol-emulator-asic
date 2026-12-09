.program eth_rx
; 10BASE-T receiver after a comparator, CLKDIV 0 at 50 or 60 MHz.
; Each bit is the level just after its Manchester midpoint. WAIT records
; the level when it arms. Arm at +3/+4 clocks (50/60 MHz) to skip the
; optional boundary and catch the next midpoint on every bit.
;
; The preamble is 1010...10 and the SFD ends in 11, so "1 then 1" marks the
; start of the frame. The frame ends when the line stops toggling: the
; data wait times out and the trap handler finishes the frame.
;
; Config: IN_BASE = JMP_PIN = RD, IN_RIGHT, AUTOPUSH (threshold 16),
; TIMEOUT 4, X = Y = bits that fit in the buffer - 1. RX DMA moves the words
; to the packet RAM. After each frame the last partial word and the number
; of unused bits (X) are pushed, and flag 1 is raised.
; Defaults below describe 50 MHz. At 60 MHz re-arm at +4 on all paths.
.define HUNT_DELAY 1
.define DATA_DELAY 0
.trap frame_end
    jmp hunt0                     ; start in the "no 1 yet" state
hunt1:
    wait any edge 0               ; the previous bit was 1
    jmp pin, data           [HUNT_DELAY]  ; 1, 1: end of the SFD
hunt0:                            ; (a 0 falls through to here)
.wrap_target
    wait any edge 0               ; looking for a 1 bit
    jmp pin, hunt1          [HUNT_DELAY]  ; (a 0 wraps back for free)
.wrap
data:
    wait any edge 0 timeout       ; mid-bit edge
    in pins, 1                    ; the bit is the level just after it
    jmp x--, data           [DATA_DELAY]   ; same re-arm time as hunt/drain
drain:
    wait any edge 0 timeout       ; buffer full: skip to the end of the frame,
    jmp drain               [HUNT_DELAY]  ; locked to the mid-bit edges like the data
                                  ; loop, so the gap to the next one is never
                                  ; mistaken for the end of the frame
frame_end:
    push                          ; partial last word
    in x, 16                      ; unused bit count (autopush)
    mov x, y
    set flag, 1
    jmp hunt0
