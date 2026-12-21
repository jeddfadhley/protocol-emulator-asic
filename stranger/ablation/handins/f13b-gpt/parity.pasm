.program parity
; Engine 2. Zip n3 (from engine 1) and n2 (wire) into groups
; of eight. Transfer the first group through the shared accumulator.
init:
    mov x, ~null
    mput mac.cfg, x
    ljmp monitor
pack:
    wait 1 flag 3
    mov osr, ~null
    clr flag, 2
    set y, 0
block:
    set x, 3
pair:
    wait 1 gpio 8 [3]
    skip flag 0
    in null, 1
    skip !flag 0
    in osr, 1
    in pins, 1
    wait 0 gpio 8 [3]
    skip flag 0
    in null, 1
    skip !flag 0
    in osr, 1
    in pins, 1
    skip !flag 4
    jmp partial
    jmp x--, pair
    jmp full
partial:
    set flag, 2
pad_group:
    jmp !x, full
    in null, 4
    jmp x--, pad_group
full:
    mov x, y
    jmp !x, give_first
    jmp x--, sub
sub:
    jmp !x, high
    jmp x--, sub2
sub2:
    jmp !x, low
    mput mac.mula, isr
    ljmp packed
high:
    set x, 1
    mov x, ::x
    mput mac.mula, x
    mput mac.mul, isr
    mput mac.macc, isr
    set y, 2
    jmp next_block
low:
    set x, 1
    mput mac.mula, x
    mput mac.macc, isr
    set y, 3
    jmp next_block
give_first:
    set x, 1
    mput mac.mula, x
    mput mac.mul, isr
    set y, 1
    set x, 0
    mput mac.give, x
    set flag, 1
next_block:
    skip flag 2
    jmp block
    ljmp packed

    nop
    nop
    nop
; Page 1, offset 0
packed:
    wait 0 flag 1
    set x, 0
    mput mac.give, x
    ljmp monitor34
capture:
; First of our two planes. X holds the first 16, Y the rest.
    wait 1 flag 6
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
; Page 2, offset 0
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
    ljmp stream
shift:
    in null, 2
    out null, 2
    jmp align
monitor:
; Check the frame gap and time the header and first plane.
; Our OSR is empty until we start packing.
    out null, 16
    wait 1 gpio 8
    skip !flag 4
    jmp timing_error
    nop [9]
    jmp stamp
monitor34:
; Rejoin on the first falling edge of plane 3.
    wait 1 gpio 8
    wait 0 gpio 8 [12]
    jmp stamp
to_high:
    wait 1 gpio 8
    jmp measure
to_low:
    wait 0 gpio 8
    jmp measure
measure:
; Add TIME at +2 to the complement taken at +14.
; X = d-13 modulo 65536. Accept [25,50).
    mov x, x + time
    set y, 25
    skip x>=y
    jmp timing_error
    mov y, y + y
    skip x<y
    jmp timing_error
    nop [4]
stamp:
    mov x, ~time [3]
    jmp !osre, watching34
    skip !flag 3
    jmp start_pack
next_edge:
    jmp pin, to_low
    jmp to_high
watching34:
    skip !flag 6
    jmp start_capture
    jmp next_edge
start_pack:
    ljmp pack
start_capture:
    ljmp capture
timing_error:
    set flag, 1
    jmp timing_error

    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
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
    ljmp stream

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
    wait 1 flag 6
rise:
    wait 1 gpio 8
    jmp emit
fall:
    wait 0 gpio 8
    jmp emit
emit:
    clr flag, 2
    skip !xneg
    set flag, 2
    mov x, x + x
    out pc, 1
zero:
    clr flag, 3
    jmp sent
one:
    set flag, 3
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
    skip !flag 6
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
    skip !flag 6
    jmp add_x
    jmp tail
add_x:
    mov x, ~x
    jmp x--, inc_x
inc_x:
    mov x, ~x
tail:
    clr flag, 6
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
    skip !flag 6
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
    skip xodd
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
    set flag, 2
    ljmp init
