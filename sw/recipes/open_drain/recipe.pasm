.program open_drain
.wrap_target
    wait 1 flag 0
    set pindirs, 1 [3]
    set pindirs, 0 [3]
    in pins, 1
    push block
.wrap
