.program manchester
    pull block
bit:
    out x, 1
    mov pins, ~x [2]
    mov pins, x
    jmp !osre, bit
    nop
done:
    jmp done
