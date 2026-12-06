.program eth_rx
; 10BASE-T Ethernet receiver. Needs a 50 MHz clock and CLKDIV 0 (5 clocks
; per bit). The input is the receive pair after a comparator.
;
; Manchester decoding: every bit has a transition in its middle, and the bit
; is the line level just after it. After each mid-bit edge the engine samples
; the line, then waits for the next edge starting 3 clocks later, which skips
; the optional transition at the bit boundary (2-3 clocks after the edge) and
; catches the next mid-bit edge (4-6 clocks after). Waiting for the edge
; re-locks the timing on every bit, so clock differences never accumulate.
;
; The preamble is 1010...10 and the SFD ends in 11, so "1 then 1" marks the
; start of the frame. The frame ends when the line stops toggling: the
; data wait times out and the trap handler finishes the frame.
;
; v5 fetch pipeline (docs/isa.md 2.1a): a taken jump costs 2 ticks, so a
; bit's 3 clocks (wait, sample, one more) leave no room for a counting jump.
; The data loop is a free .wrap loop over two bits: the first bit's spare
; clock counts both (X + OSR, OSR = 0xFFFE), the second's tests for a full
; buffer (a jump that is taken only then). Hunting has no wrap left, so its
; "0 after 0" path is unrolled three times; only a fourth 0 in a row (never
; in a preamble) re-waits a clock late. The full-buffer jump lands a clock
; late; the drain re-locks onto the mid-bit edges by itself, and TIMEOUT 6
; (eth_rx_cfg) keeps it from taking a gap for the end of the frame before
; it has (worst case 7 waiting ticks: a mid-bit edge 4 clocks after the
; last one missed, or locked onto a boundary edge).
;
; Config: IN_BASE = JMP_PIN = RD, IN_RIGHT, AUTOPUSH (threshold 16),
; TIMEOUT 6, X = Y = bits that fit in the buffer - 1 (an even number of
; bits). RX DMA moves the words to the packet RAM. After each frame the last
; partial word and the number of unused bits (bits that fit - 1 - bits
; received) are pushed, and flag 1 is raised. Bits are counted in pairs: a
; frame that ends after an odd number of bits (never a valid frame) is
; reported one bit longer, so the bits of its last partial word come out
; one place late.
.pipelined
.trap frame_end
    set x, 1
    mov osr, ~x                   ; OSR = 0xFFFE: X + OSR counts two bits
    mov y, ~y                     ; Y = bits that fit (one more than set)
    jmp y--, start
start:
    mov y, ~y
    mov x, y
    jmp hunt0                     ; start in the "no 1 yet" state
; Every hunting path below restarts its wait exactly 3 clocks after the
; edge it caught (a taken jump with [1] and a fall-through with [1] cost the
; same), so the engine stays locked to the mid-bit edges.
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
    in pins, 1                    ; the bit is the level just after it
    mov x, x + osr                ; two more bits (this one and the next)
    wait any edge 0 timeout       ; 3 clocks after the edge
    in pins, 1
    jmp !x, drain                 ; buffer full (otherwise falls through, free)
.wrap
drain:
    wait any edge 0 timeout       ; buffer full: skip to the end of the frame,
    jmp drain               [1]   ; locked to the mid-bit edges like the data
                                  ; loop, so the gap to the next one is never
                                  ; mistaken for the end of the frame
frame_end:
    push                          ; partial last word
    jmp x--, unused               ; (X counted one more than v4 did)
unused:
    in x, 16                      ; unused bit count (autopush)
    mov x, y
    set flag, 1
    jmp hunt0
