; TALLY receiver, engine 0: CLK/DAT timing -> bit events on the uio bus.
; IN_BASE = 9 (DAT), JMP_PIN = 8 (CLK), OUT_BASE = 0, OUT_COUNT = 3,
; SIDE_BASE = 7, IN shifts right, OUT shifts left, CLKDIV 0.
; Bus: pin 0 = B (bit), pin 1 = junk, pin 2 = M (burst of 5: marker),
;      pin 7 = S (strobe, one clock).
; Every burst gives three events, B = n1, n0, d where n1 n0 = low bits of
; (pulses - 1). Start marker: (M,B) = 10 10 11. End marker: 10 10 10.
; Any CLK timing error goes to sync: silence until a message boundary.
; r, f = the clock at which a rise / fall is first seen.
.program tally_front
.side_set 1
.wrap_target
sync:
    set x, 31           side 0        ; CLK low for 32 x 11 clocks more
sl:
    jmp pin, sync       side 0        ; (about f+590 in all after a marker)
    jmp x--, sl         side 0 [9]
    wait 1 gpio 8       side 0        ; first burst of a message
burst:
    set y, 7            side 0 [3]    ; Y = 7 - (pulses - 1)
pulse:
    in pins, 1          side 0 [15]   ; d
    set x, 11           side 0 [15]
    jmp pin, hl         side 0        ; r+37..39: must still be high
    jmp sync            side 0
hl:
    jmp pin, hh         side 0        ; until r+60..62
    set x, 11           side 0 [15]   ; fell
    nop                 side 0 [15]
    nop                 side 0 [4]
    jmp pin, sync       side 0        ; f+38..39: low too short
ll:
    jmp pin, again      side 0        ; until f+61..62: same burst
    jmp x--, ll         side 0
    mov y, ~y           side 0 [15]   ; burst over: low 3 bits = pulses - 1
    mov pins, y         side 0 [8]    ; M (and junk)
    in y, 2             side 0
    mov osr, isr        side 0        ; n1 n0 d on top
    set x, 2            side 0
bl:
    out pins, 1         side 1        ; B and strobe together
    jmp x--, bl         side 0 [15]
    set x, 27           side 0 [15]
    jmp pin, sync       side 0        ; f+158..159: gap too short
gl:
    jmp pin, burst      side 0        ; until f+240..242: next burst
    jmp x--, gl         side 0 [1]
    jmp sync            side 0
again:
    jmp y--, pulse      side 0 [3]
    jmp sync            side 0        ; 9 pulses
hh:
    jmp x--, hl         side 0        ; else high too long: wrap to sync
.wrap
