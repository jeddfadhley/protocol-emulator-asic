.program dma
.side_set 1
    set x, 5 side 1
words:
    pull side 1                ; DMA refills from six RAM words (FIFO holds four)
    out pins, 1 side 1         ; emit the low bit of each word
    jmp x--, words side 1
.wrap_target
park: nop side 0
.wrap
