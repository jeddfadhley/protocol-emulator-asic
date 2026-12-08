.program preamble_sync
    wait 1 flag 0
bit:
    out pins, 1 [2]
    jmp x--, bit
    set pins, 0
done:
    jmp done
