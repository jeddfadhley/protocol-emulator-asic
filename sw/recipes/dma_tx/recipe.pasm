.program dma_tx
bit:
    out pins, 1
    jmp x--, bit
    set flag, 0
done:
    jmp done
