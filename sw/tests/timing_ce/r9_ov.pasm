.program ov
; Judge 3, round 9 (CE-R9-2): the wait reads the pin the TX data just drove
; (IN_BASE = OUT_BASE). Through the pad (or LOOPBACK) the data decides when the
; wait ends. Flagged since round 9: a wait on a pin the program writes with data.
.trap late
.wrap_target
    pull
    out pins, 1   [3]        ; a TX data bit on pin OUT_BASE; 4 ticks to pass the synchroniser
    wait 1 pin 0 timeout     ; bit 1: completes at once. bit 0: stalls until TIMEOUT, then traps
late:
    set pins, 1              ; an edge on the SET pin
    set pins, 0
.wrap
