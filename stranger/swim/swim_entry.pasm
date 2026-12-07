.program swim_entry
; SWIM entry sequence (STM8 SWIM, UM0470): the line is pulled low, then
; 4 pulses at ~1 kHz and 4 pulses at ~2 kHz, then released.
; Runs on engine 1. One tick = 250 clocks = 5 us (CLKDIV = 249 at 50 MHz).
; Open drain: PIN_OUT[SWIM] = 0, the program drives the direction.
; Config: set_base = SWIM, set_count = 1, X = 3, Y = 3 (loop counts).
;
; What sigrok's decoder checks: rising edge to rising edge, four equal
; periods then four of half that length (within 2 samples). Long period:
; 192 ticks = 0.96 ms; short period: 96 ticks = 0.48 ms. Every path from
; one rising edge to the next is counted below; the two loops follow each
; other with no instruction in between so the period across the boundary
; is exactly a long one.
;
; At the end it raises flag 0: the frame engine then waits for the
; target's synchronization frame.

    set pindirs, 1  [31]    ; initial low: 32 + 32 + 32 = 96 ticks
    nop             [31]
    nop             [31]
long:                       ; 4 x (96 high + 96 low) = 4 x 192 ticks
    set pindirs, 0  [31]    ; rising edge
    nop             [31]
    nop             [31]
    set pindirs, 1  [31]
    nop             [31]
    jmp y--, long   [31]
short:                      ; 4 x (48 high + 48 low) = 4 x 96 ticks
    set pindirs, 0  [31]    ; rising edge
    nop             [15]
    set pindirs, 1  [31]
    jmp x--, short  [15]
    set pindirs, 0          ; last rising edge: 96 ticks after the previous one
    set flag, 0             ; entry done
halt:
    wait 1 flag 7           ; flag 7 is never raised: stop here
