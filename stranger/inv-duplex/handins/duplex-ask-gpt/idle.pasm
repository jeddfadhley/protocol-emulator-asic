.program idle
.trap elapsed
; Continuous high-run monitor, TIMEOUT=598. The first wait for
; low evaluates on high samples 2..600. Subsequent waits extend
; the same idle interval. Only read these flags with SKIP or WAKE.
reset:
    clr flag, 6
    clr flag, 7
    set x, 4
    wait 1 pin 0
section:
    wait 0 pin 0 timeout
    jmp reset
elapsed:
    set flag, 7                 ; burst over
    jmp x--, section
    set flag, 6                 ; ~3000 high, OK to transmit
    wait 0 pin 0
    jmp reset
