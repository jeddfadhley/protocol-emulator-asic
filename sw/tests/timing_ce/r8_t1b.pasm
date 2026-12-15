; timing-config: push_thresh=0
.program t1b
    skip pin
    in null, 16
    push iffull noblock
    nop
    set pins, 1
h:  jmp h
