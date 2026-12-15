; Seesaw glitch watcher (task f18b), engine 1 at CLKDIV 0, listen only.
;
; Every run of every label (Q, E, W, X) in a valid Seesaw capture is at
; least 28 samples long. After each change on either wire this engine checks
; that the next change does not come within the following ~27 samples; if it
; does, it raises flag 2, which the receiver (engine 0) reads at the end of
; the message. Engine 0 times every run it sees exactly; this engine covers
; the short runs that start and end while engine 0 is still busy after an
; edge (two changes close together).
;
; Pins: IN_BASE = 8 (pin 0 = EAST), JMP_PIN = 9 (WEST). `wait any edge 0`
; ends on a change of EAST; `wake pin` / `wake !pin` makes it also end when
; WEST leaves its present level. TIMEOUT (set by the host) makes the
; checking wait trap to `idle` once the run is long enough.

.program glitch_watch
.trap idle

idle:                       ; no change for a while: wait for the next one
    jmp pin, idle_w
    wake pin
    wait any edge 0         ; EAST changes or WEST rises
    jmp chk
idle_w:
    wake !pin
    wait any edge 0         ; EAST changes or WEST falls
chk:                        ; a change just happened: the new run must last
    jmp pin, chk_w
    wake pin
    wait any edge 0 timeout ; trap (to idle) = the run is long enough
    set flag, 2             ; another change too soon: a run < 28
    jmp chk
chk_w:
    wake !pin
    wait any edge 0 timeout
    set flag, 2
    jmp chk
