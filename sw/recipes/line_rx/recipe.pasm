.program line_rx
    wait 0 gpio 9
    wait any edge 1
    set x, 7
bit:
    wait any edge 1
    in pins, 1
    jmp x--, bit
done:
    jmp done
