.program t0
; timing-config: pull_thresh=0
; pull_thresh given to the tool as 0 (the register encoding of 16)
    pull
    skip pin
    out null, 16
    jmp !osre, c
    nop [7]
c:  set pins, 1
    set pins, 0
h:  jmp h
