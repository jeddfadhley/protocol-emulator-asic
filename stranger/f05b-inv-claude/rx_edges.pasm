; RAILFLIP-T2 receiver, engine 0: edges -> bits, and the edge timing.
;
; Config (handin.py): CLKDIV 0, IN_BASE 8 (pin 0 = Z = ui_in[0], pin 1 = O =
; ui_in[1]), JMP_PIN 9 (O), OUT_RIGHT, TIMEOUT (handin.py), TRAP = eof.
;
; Every edge of either wire is one bit: Z -> 0, O -> 1. The program tracks the
; two wire levels in its PC (states s00, s10, s01, s11 = Z level, O level) and
; waits, level-sensitive, for Z to change (wait) or O to change (wake), so no
; edge is lost even if it comes while the program is busy.
;
; Per bit it hands engine 1 the bit through the event flags:
;   flag 1 = the bit value (written first), then flag 0 = "bit ready".
; Timing (the interval between consecutive edges, spec step 2):
;   - shorter than 40 samples: flag 2 (frame error), measured with TIME;
;   - no edge within 60 samples: the wait times out (TIMEOUT) and traps to
;     eof: the frame has ended; flag 3 tells engine 1. eof then checks that
;     the wires are still low about 490 samples after the last edge (no edge
;     at 61..~490); flag 2 if not.
; Flag 2 is the shared "this frame is bad" flag; engine 1 clears it.
;
; Registers: X scratch / next state, OSR next state (mov pc), ISR = ~(time of
; the last edge + 8), Y = 31 (the lower bound), 0 for a frame's first edge.
.program rx_edges
.trap eof
.define S00 10
.define S10 13
.define S01 22
.define S11 31

; ---- between frames (and at restart): wait, no limit, for a first edge ----
idle:
    set y, 0                    ; no lower bound for a frame's first edge
idle_w:
    wake pin                    ; O rises ...
    wait 1 pin 0        [1]     ; ... or Z rises ([1]: same timing as s00)
s00c:
    jmp pin, s00o
    clr flag, 1                 ; Z rose: bit 0
    set x, S10
    jmp com
s00o:
    set flag, 1                 ; O rose: bit 1
    set x, S01
    jmp com

; ---- in-frame states: wait for the next edge, at most 60 samples ----------
; From a wait's completion to the jmp pin's end every path is 2 ticks.
s00:                            ; Z low, O low (address S00)
    wake pin
    wait 1 pin 0 timeout
    jmp s00c
s10:                            ; Z high, O low (S10)
    wake pin                    ; O rises ...
    wait 0 pin 0 timeout        ; ... or Z falls
    jmp pin, s10o       [1]
    clr flag, 1
    set x, S00
    jmp com
s10o:
    set flag, 1
    set x, S11
    jmp com
s01:                            ; Z low, O high (S01)
    wake !pin                   ; O falls ...
    wait 1 pin 0 timeout        ; ... or Z rises
    jmp pin, s01z       [1]     ; O still high: it was Z
    set flag, 1                 ; O fell: bit 1
    set x, S00
    jmp com
s01z:
    clr flag, 1
    set x, S11
    jmp com
s11:                            ; Z high, O high (S11)
    wake !pin
    wait 0 pin 0 timeout
    jmp pin, s11z       [1]
    set flag, 1
    set x, S10
    jmp com
s11z:
    clr flag, 1
    set x, S01
    jmp com

; ---- after every edge: hand over the bit, time the interval ---------------
; TIME is read at the same offset from every edge.
; X = t_now - (t_prev + 8) - 1 = d - 9.
com:
    set flag, 0                 ; bit ready (flag 1 was written a tick before)
    mov osr, x                  ; next state
    mov x, time         [6]
    mov x, x + isr              ; X = d - 9
    mov isr, ~time              ; ~(t_now + 8)
    skip x>=y                   ; d >= 40  <=>  X >= 31 (Y = 0 on a first edge)
    set flag, 2                 ; interval < 40 samples
    set y, 31
    mov pc, osr

; ---- no edge for 60 samples: the frame has ended ---------------------------
; The gap check reads the pins as late as it can while the idle wait is still
; armed in time for an edge at e+500 (so that edge is timed exactly): it sees
; sample e+496 (e = the last edge). An edge at e+497..e+499 (an error) is
; not caught.
eof:
    set flag, 3                 ; end of frame, for engine 1
    set x, 29           [12]
eof_gap:
    jmp x--, eof_gap    [13]    ; 30 x 14 ticks
    set y, 0                    ; no lower bound for the next frame's first edge
    mov osr, pins
    out x, 2                    ; X = O:Z
    jmp !x, idle_w
    set flag, 2                 ; an edge 61..496 samples after the frame
    jmp idle_w
