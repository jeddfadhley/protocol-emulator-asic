.program stepper_motor
.trap finish

.wrap_target
    set x, 0
    mov y, ~null            ; default increment = -1
    wait 1 edge 0           ; first STEP, no timeout during idle
    skip !pin               ; sample DIR once, before it can change
    set y, 1
count:
    mov x, x + y            ; count the rising edge just seen
    wait 1 edge 0 timeout   ; see low then high again, or end the move
    jmp count
finish:
    in x, 16                ; autopush one signed word to RX DMA
.wrap
