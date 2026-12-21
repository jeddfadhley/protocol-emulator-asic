.program data
; Engine 1. Capture the first plane for retransmission on flag 0.
init:
    wait 1 flag 2
    set y, 7
n3:
    wait 1 gpio 8
    in pins, 1
    wait 0 gpio 8
    in pins, 1
    skip !flag 4
    jmp pad1
    jmp y--, n3
    mov x, isr
    set y, 7
n3b:
    wait 1 gpio 8
    in pins, 1
    wait 0 gpio 8
    in pins, 1
    skip !flag 4
    jmp pad1
    jmp y--, n3b
pad1:
    jmp !y, padded
    in null, 2
    jmp y--, pad1
padded:
    mov y, isr
    skip flag 7
    mov x, isr
    mov osr, null
; Make the next n3 available before the corresponding n2.
    clr flag, 0
    skip !xneg
    set flag, 0
    mov x, x + x
    mov isr, x
    wait 1 gpio 8 [6]
arrived:
    jmp pin, rising
    skip !flag 4
    jmp relay_end
emit_pair:
    mov x, isr
    out null, 1
    skip !osre
    mov x, y
    skip !osre
    mov osr, null
    clr flag, 0
    skip !xneg
    set flag, 0
    mov x, x + x
    mov isr, x
    mov x, ~time
    jmp pin, hold_high
    nop [13]
    jmp pin, invalid
    wait 1 gpio 8
    mov x, x + time
    page 1
    mov pc, x
hold_high:
    nop [13]
    jmp pin, high_ok
invalid:
    set flag, 1
    jmp invalid
high_ok:
    wait 0 gpio 8
    mov x, x + time
    page 1
    mov pc, x
rising:
    jmp emit_pair [1]
relay_end:
    ljmp capture

; Page 1, offset 0
    jmp relay_bad
    jmp relay_bad
    jmp relay_bad
    jmp relay_bad
    jmp relay_bad
    jmp relay_bad
    jmp relay_bad
    jmp relay_bad
    jmp relay_bad
    jmp relay_bad
    jmp relay_bad
    jmp relay_bad
    jmp relay_bad
    jmp relay_bad
    jmp relay_bad
    jmp relay_bad
    jmp relay_bad
    jmp relay_ok
    jmp relay_ok
    jmp relay_ok
    jmp relay_ok
    jmp relay_ok
    jmp relay_ok
    jmp relay_ok
    jmp relay_ok
    jmp relay_ok
    jmp relay_ok
    jmp relay_ok
    jmp relay_ok
    jmp relay_ok
    jmp relay_ok
    jmp relay_ok
    jmp relay_ok
    jmp relay_ok
    jmp relay_ok
    jmp relay_ok
    jmp relay_ok
    jmp relay_ok
    jmp relay_ok
    jmp relay_ok
    jmp relay_ok
    jmp relay_ok
    jmp relay_bad
    jmp relay_bad
    jmp relay_bad
    jmp relay_bad
    jmp relay_bad
    jmp relay_bad
    jmp relay_bad
    jmp relay_bad
    jmp relay_bad
    jmp relay_bad
    jmp relay_bad
    jmp relay_bad
    jmp relay_bad
    jmp relay_bad
    jmp relay_bad
    jmp relay_bad
    jmp relay_bad
    jmp relay_bad
relay_bad:
    set flag, 1
    jmp relay_bad
relay_ok:
    ljmp arrived

; Page 2, offset 0
capture:
; First of our two planes. X holds the first 16, Y the rest.
    wait 1 flag 5
    set y, 7
half1:
    wait 1 gpio 8
    in pins, 1
    wait 0 gpio 8
    in pins, 1
    skip !flag 4
    jmp pad
    jmp y--, half1
    mov x, isr
    set y, 7
half2:
    wait 1 gpio 8
    in pins, 1
    wait 0 gpio 8
    in pins, 1
    skip !flag 4
    jmp pad
    jmp y--, half2
pad:
    jmp !y, ready
    in null, 2
    jmp y--, pad
ready:
    mov y, isr
    skip flag 7
    mov x, isr
    ljmp plane_b
plane_b:
; The OSR count can count the first sixteen edges.
    mov osr, null
loop_b:
    wait 1 gpio 8
    in pins, 1
    wait 0 gpio 8
    in pins, 1
    out null, 2
    skip !flag 4
    jmp align
    jmp !osre, loop_b
    mov osr, isr
    ljmp rest
align:
    jmp !osre, shift
    mov osr, isr
    ljmp watch
shift:
    in null, 2
    out null, 2
    jmp align
watch:
; A marker at CLK+26 gives a new reference even when
; the next edge has arrived before we sample at +62.
    wait 1 flag 3
    jmp pin, was_high
    skip !flag 5
    jmp ready7
    nop [5]
    jmp pin, bad
    nop [23]
    jmp pin, watch
    jmp bad
was_high:
    nop [7]
    jmp pin, check_low
    jmp bad
check_low:
    nop [23]
    jmp pin, bad
    jmp watch
bad:
    set flag, 1
    jmp bad
ready7:
    ljmp stream

; Page 3, offset 0
rest:
    wait 1 gpio 8
    in pins, 1
    wait 0 gpio 8
    in pins, 1
    skip !flag 4
    jmp fill7
    wait 1 gpio 8
    in pins, 1
    wait 0 gpio 8
    in pins, 1
    skip !flag 4
    jmp fill6
    wait 1 gpio 8
    in pins, 1
    wait 0 gpio 8
    in pins, 1
    skip !flag 4
    jmp fill5
    wait 1 gpio 8
    in pins, 1
    wait 0 gpio 8
    in pins, 1
    skip !flag 4
    jmp fill4
    wait 1 gpio 8
    in pins, 1
    wait 0 gpio 8
    in pins, 1
    skip !flag 4
    jmp fill3
    wait 1 gpio 8
    in pins, 1
    wait 0 gpio 8
    in pins, 1
    skip !flag 4
    jmp fill2
    wait 1 gpio 8
    in pins, 1
    wait 0 gpio 8
    in pins, 1
    skip !flag 4
    jmp fill1
    wait 1 gpio 8
    in pins, 1
    wait 0 gpio 8
    in pins, 1
    jmp send
fill7:
    in null, 2
fill6:
    in null, 2
fill5:
    in null, 2
fill4:
    in null, 2
fill3:
    in null, 2
fill2:
    in null, 2
fill1:
    in null, 2
send:
    ljmp watch

    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
; Page 4, offset 0
    jmp zero
    jmp one
stream:
; Plane 7. Emit the previous two planes, then reuse the
; vacated bits of X for our half of the p0 validity mask.
    wait 1 flag 5
rise:
    wait 1 gpio 8
    jmp emit
fall:
    wait 0 gpio 8
    jmp emit
emit:
    clr flag, 0
    skip !xneg
    set flag, 0
    mov x, x + x
    out pc, 1
zero:
    clr flag, 1
    jmp sent
one:
    set flag, 1
    jmp sent
sent:
    skip !flag 4
    jmp final
    jmp !osre, normal
    mov osr, isr
    mov isr, x
    mov x, y
    mov y, isr
    nop [9]
    skip !flag 5
    jmp add_y
    jmp tail
add_y:
    mov y, ~y
    jmp y--, inc_y
inc_y:
    mov y, ~y
    jmp tail
normal:
    nop [13]
    skip !flag 5
    jmp add_x
    jmp tail
add_x:
    mov x, ~x
    jmp x--, inc_x
inc_x:
    mov x, ~x
tail:
    clr flag, 5
    jmp pin, fall
    jmp rise
final:
    ljmp count

    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
; Page 5, offset 0
count:
    jmp !osre, more7
    jmp size7
more7:
    out null, 2
    jmp !osre, more6
    jmp size6
more6:
    out null, 2
    jmp !osre, more5
    jmp size5
more5:
    out null, 2
    jmp !osre, more4
    jmp size4
more4:
    out null, 2
    jmp !osre, more3
    jmp size3
more3:
    out null, 2
    jmp !osre, more2
    jmp size2
more2:
    out null, 2
    jmp !osre, more1
    jmp size1
more1:
    out null, 2
size0:
    mov osr, y
    set y, 0 [0]
    jmp counted
size1:
    mov osr, y
    set y, 1 [0]
    jmp counted
size2:
    mov osr, y
    set y, 2 [2]
    jmp counted
size3:
    mov osr, y
    set y, 3 [4]
    jmp counted
size4:
    mov osr, y
    set y, 4 [6]
    jmp counted
size5:
    mov osr, y
    set y, 5 [8]
    jmp counted
size6:
    mov osr, y
    set y, 6 [10]
    jmp counted
size7:
    mov osr, y
    set y, 7 [12]
    jmp counted
counted:
; The final mask bit arrives by +26. Keep the first p0
; sample in X during the alignment of the last mask word.
    skip !flag 5
    jmp set_last
    jmp aligned
set_last:
    mov x, ~x
    jmp x--, inc_last
inc_last:
    mov x, ~x
aligned:
    mov isr, x
    wait 1 gpio 8
    mov x, pins
    page 6
    mov pc, y

    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
; Page 6, offset 0
    jmp zeros7
    jmp zeros6
    jmp zeros5
    jmp zeros4
    jmp zeros3
    jmp zeros2
    jmp zeros1
    jmp zeros0 [3]
zeros7:
    in null, 14
    jmp zeros0 [1]
zeros6:
    in null, 12
    jmp zeros0 [1]
zeros5:
    in null, 10
    jmp zeros0 [1]
zeros4:
    in null, 8
    jmp zeros0 [1]
zeros3:
    in null, 6
    jmp zeros0 [1]
zeros2:
    in null, 4
    jmp zeros0 [1]
zeros1:
    in null, 2
    jmp zeros0 [1]
zeros0:
    skip flag 7
    mov osr, isr
    ljmp verify
; Plane 8 clock interval table, 38 to 62 inclusive.
    jmp measured
    jmp measured
    jmp measured
    jmp measured
    jmp measured
    jmp measured
    jmp measured
    jmp measured
    jmp measured
    jmp measured
    jmp measured
    jmp measured
    jmp measured
    jmp measured
    jmp measured
    jmp measured
    jmp measured
    jmp measured
    jmp measured
    jmp measured
    jmp measured
    jmp measured
    jmp measured
    jmp measured
    jmp measured
bad_width:
    set flag, 1
    jmp bad_width
measured:
    mov x, pins
    ljmp verify
    jmp bad_width
    jmp bad_width
    jmp bad_width
    jmp bad_width
    jmp bad_width
    jmp bad_width
    jmp bad_width
    jmp bad_width

; Page 7, offset 0
    jmp ok [2]
    jmp compare
check:
; Check for early rising edges at +37, then time the wait.
    jmp pin, error
    wait 1 gpio 8 [4]
    mov x, x + time
    page 6
    mov pc, x
verify:
    out pc, 1
compare:
    skip !xodd
    jmp error
ok:
    mov x, ~time
    jmp pin, falling
    skip !flag 7
    jmp long
    jmp y--, another
    jmp done
another:
    jmp check [15]
long:
    jmp !osre, another
    mov osr, isr
    clr flag, 7
    jmp check [13]
falling:
    nop [18]
    jmp pin, held_high
    jmp error
held_high:
    wait 0 gpio 8 [4]
    mov x, x + time
    page 6
    mov pc, x
error:
    set flag, 1
    jmp error
done:
    set flag, 0
; Done at +22 from the last fall. Keep flag 4 set until
; +150. Engine 2 tests it at +1 from the next rise.
    nop [31]
    nop [31]
    nop [31]
    nop [30]
    clr flag, 4
    ljmp init
