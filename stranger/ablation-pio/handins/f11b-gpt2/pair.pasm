.program pair
; Tick = 4 clocks, U = 32 ticks. Assemble two cells per iteration.
.wrap_target
    wait 1 flag 0 [5]
pair:
    set x, 5
bitloop:
    set flag, 1 [4]
    in pins, 1
    jmp x--, bitloop [1]
    mov osr, isr
    out null, 10
cell:
    out x, 1
    out y, 2
    jmp !x, a_first
    set x, 1
    jmp polarity
a_first:
    set x, 2 [1]
polarity:
    jmp !osre, lead     ; first cell goes high to low
    mov x, ~x           ; second goes low to high
lead:
    mov pins, x
    set x, 3
    jmp test
decrement:
    jmp x--, test [3]
test:
    jmp y--, decrement [27]
    jmp !osre, falling
    set pins, 3
    jmp rest
falling:
    set pins, 0 [1]
rest:
    jmp x--, another
    jmp !osre, second
    jmp pin, pair [2]   ; pin 2 still high if there are more bits
    set flag, 3
.wrap
another:
    jmp rest [30]
second:
    nop [31]
    jmp cell [20]
