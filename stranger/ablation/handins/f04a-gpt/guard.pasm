.program guard
; Check continuously while runs.pasm handles the previous edge.
; Each high test jumps over a failure branch. Capture the last
; sixteen levels as one word, across the page boundary.
    jmp rise
bad_high:
    set flag, 6
    set flag, 7
    wait 0 pin 0
    jmp rise
.wrap_target
rise:
    wait 1 pin 0
    jmp pin, h1
    jmp bad_high
h1:
    jmp pin, h2
    jmp bad_high
h2:
    jmp pin, h3
    jmp bad_high
h3:
    jmp pin, h4
    jmp bad_high
h4:
    jmp pin, h5
    jmp bad_high
h5:
    jmp pin, h6
    jmp bad_high
h6:
    jmp pin, h7
    jmp bad_high
h7:
    jmp pin, h8
    jmp bad_high
h8:
    jmp pin, h9
    jmp bad_high
h9:
    jmp pin, h10
    jmp bad_high
h10:
    jmp pin, h11
    jmp bad_high
h11:
    jmp pin, h12
    jmp bad_high
h12:
    jmp pin, h13
    jmp bad_high
h13:
    jmp pin, h14
    jmp bad_high
h14:
    jmp pin, h15
    jmp bad_high
h15:
    jmp pin, h16
    jmp bad_high
h16:
    jmp pin, h17
    jmp bad_high
h17:
    jmp pin, h18
    jmp bad_high
h18:
    jmp pin, h19
    jmp bad_high
h19:
    jmp pin, h20
    jmp bad_high
h20:
    jmp pin, h21
    jmp bad_high
h21:
    jmp pin, h22
    jmp bad_high
h22:
    in pins, 1
    in pins, 1
    in pins, 1
    in pins, 1
    in pins, 1
    in pins, 1
    in pins, 1
    in pins, 1
    in pins, 1
    in pins, 1
    in pins, 1
    in pins, 1
    in pins, 1
    in pins, 1
    in pins, 1
    in pins, 1
    mov x, ~isr
    jmp !x, fall
    set flag, 6
    set flag, 7
fall:
    wait 0 pin 0
    jmp pin, bad_low
    jmp pin, bad_low
    jmp pin, bad_low
    jmp pin, bad_low
    jmp pin, bad_low
    jmp pin, bad_low
    jmp pin, bad_low
    jmp pin, bad_low
    jmp pin, bad_low
    jmp pin, bad_low
    jmp pin, bad_low
    jmp pin, bad_low
    jmp pin, bad_low
    jmp pin, bad_low
    jmp pin, bad_low
    jmp pin, bad_low
    jmp pin, bad_low
    jmp pin, bad_low
    jmp pin, bad_low
    jmp pin, bad_low
    jmp pin, bad_low
    jmp pin, bad_low
    jmp pin, bad_low
    jmp pin, bad_low
    jmp pin, bad_low
    jmp pin, bad_low
    jmp pin, bad_low
    jmp pin, bad_low
    jmp pin, bad_low
    jmp pin, bad_low
    jmp pin, bad_low
    jmp pin, bad_low
    jmp pin, bad_low
    jmp pin, bad_low
    jmp pin, bad_low
    jmp pin, bad_low
    jmp pin, bad_low
    jmp pin, bad_low
.wrap
bad_low:
    set flag, 6
    set flag, 7
    ljmp rise
