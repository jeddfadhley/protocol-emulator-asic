.program decode
; Engine 0. CLK is pin 8, jmp pin is DAT. Start the MAC on engine 2.
start:
    clr flag, 3
    clr flag, 1
    clr flag, 5
    clr flag, 6
    clr flag, 7
    set y, 0
    mov isr, null
    set x, 1
; Header high pair to OSR, next four bits to ISR.
    wait any edge 0
    skip pin
    in null, 1
    skip !pin
    in x, 1
    set flag, 1
    wait any edge 0
    skip pin
    in null, 1
    skip !pin
    in x, 1
    in null, 13
    mov x, isr
    mov x, x + x
    mov osr, x
    set x, 1
    mov isr, null
    wait any edge 0
    skip pin
    in null, 1
    skip !pin
    in x, 1
    wait any edge 0
    skip pin
    in null, 1
    skip !pin
    in x, 1
    wait any edge 0
    skip pin
    in null, 1
    skip !pin
    in x, 1
    wait any edge 0
    skip pin
    in null, 1
    skip !pin
    in x, 1
    wait any edge 0
    set x, 1
    skip !pin
    set x, 17
    mov x, x + isr
    mov isr, null
    ljmp dispatch
fault:
    set flag, 1
    jmp fault

    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
; Page 1, offset 0
    jmp tab0
    jmp tab1
    jmp tab2
    jmp tab3

    nop
    nop
    nop
    nop
; Page 1, offset 8
    mget osr, mac.acc1
    set x, 3
    mput mac.log, x
    jmp bit

; Page 1, offset 12
    mget osr, mac.acc0
    set x, 4
    mput mac.log, x
    jmp bit

; Page 1, offset 16
    set x, 1
    mput mac.mul, x
    mget osr, mac.acc0
; One pass per bit on plane 7. X = 1 + (p1 n1 n0 p3 p2).
bit:
    wait any edge 0
    jmp !y, last
sample:
    set x, 1
    skip !pin
    set x, 2
    mov x, x + x
    skip flag 0
    jmp x--, next0
next0:
    mov x, x + x
    skip flag 1
    jmp x--, next1
next1:
    mov x, x + x
    skip flag 2
    jmp x--, next2
next2:
    mov x, x + x
    skip flag 3
    jmp x--, next3
next3:
dispatch:
    out pc, 2
tab0:
    page 4
    mov pc, x
tab1:
    page 5
    mov pc, x
tab2:
    page 6
    mov pc, x
tab3:
    page 7
    mov pc, x
result:
    in x, 4
    jmp y--, more
    skip !flag 4
    jmp final
    ljmp header
final:
    ljmp finish
more:
    jmp !osre, bit
    mget x, mac.lgq
    mov pc, x
last:
    set flag, 4
    jmp sample

    nop
    nop
    nop
    nop
    nop
    nop
; Page 2, offset 0
header:
    mov y, isr
    push
    wait 0 gpio 8
    skip !flag 5
    jmp pin, err
    skip !flag 6
    jmp test_one
    jmp good
test_one:
    jmp pin, good
err:
    ljmp fault
good:
    clr flag, 1
    clr flag, 5
    clr flag, 6
    set x, 8
    skip x>=y
    set flag, 7
    skip x!=y
    set flag, 7
    set flag, 2
; Plane 1. Signal final pair at the rise, hold through the fall.
    mov x, y
first:
    wait 1 gpio 8
    jmp !x, first_end
    wait 0 gpio 8
    jmp x--, first
first_end:
    set flag, 4
    wait 0 gpio 8 [14]
    clr flag, 4
    set flag, 3
    set x, 2
    mov isr, x
    mov x, y
; Plane 2. Fetch the first group when engine 2 offers it.
second:
    wait 1 gpio 8
    skip !flag 1
    jmp fetch
continue2:
    jmp !x, second_end
    wait 0 gpio 8
    jmp x--, second
fetch:
    mget osr, mac.acc0
    mput mac.give, isr
    clr flag, 1
    jmp continue2
second_end:
    set flag, 4
    wait 0 gpio 8 [15]
    clr flag, 4
    set flag, 5
    mov x, y
third:
    wait 1 gpio 8
    skip !flag 1
    jmp fetch3
continue3:
    jmp !x, third_end
    wait 0 gpio 8
    jmp x--, third
fetch3:
    mget osr, mac.acc0
    mput mac.give, isr
    clr flag, 1
    jmp continue3
third_end:
    set flag, 4
    wait 0 gpio 8 [14]
    clr flag, 4

    nop
    nop
    nop
    nop
; Page 3, offset 0
    mov x, y
plane4:
    wait 1 gpio 8
    jmp !x, end4
    wait 0 gpio 8
    jmp x--, plane4
end4:
    set flag, 4
    wait 0 gpio 8 [12]
    clr flag, 4
    set flag, 6
    mov x, y
; Send a marker 26 clocks after each edge to engine 1.
plane5:
    wait 1 gpio 8
    jmp !x, end5
    nop [23]
    set flag, 3
    wait 0 gpio 8 [25]
    set flag, 3
    jmp x--, plane5
end5:
    set flag, 4 [23]
    set flag, 3
    wait 0 gpio 8 [12]
    clr flag, 4
    nop [11]
    set flag, 3
    mov x, y
; Send a marker 26 clocks after each edge to engine 1.
plane6:
    wait 1 gpio 8
    jmp !x, end6
    nop [23]
    set flag, 3
    wait 0 gpio 8 [25]
    set flag, 3
    jmp x--, plane6
end6:
    set flag, 4 [23]
    set flag, 3
    wait 0 gpio 8 [12]
    clr flag, 4
    mov y, y + y
    set x, 1
    mov y, y + x
    set x, 2
    mput mac.log, x
    mov isr, null
    set flag, 5
    set flag, 6 [4]
    set flag, 3
    ljmp bit
finish:
; Send remaining byte (or zero for even N). Wait for both masks.
    clr flag, 0
    clr flag, 2
    push
    wait 1 flag 0
    wait 1 flag 2
    set x, 2
    mput mac.give, x
    ljmp start

    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
; Page 4, offset 0
; Address 1..32. The two high data bits select the page.
    nop
    jmp x--, t0vany
    jmp t0n0_0
    jmp t0n0_0
    jmp t0v1
    jmp t0n0_0
    jmp t0n1_1
    jmp t0n9_1
    jmp t0n3_0
    jmp t0n0_0
    jmp t0v1
    jmp t0n2_1
    jmp t0n3_0
    jmp t0n7_1
    jmp t0n3_0
    jmp t0n3_0
    jmp t0n3_any
    jmp x--, t0v0
    jmp x--, t0v1
    jmp x--, t0v1
    jmp t0n8_0
    jmp t0n1_1
    jmp t0n1_any
    jmp t0n5_0
    jmp t0n1_1
    jmp t0n2_1
    jmp t0n6_0
    jmp t0n2_any
    jmp t0n2_1
    jmp t0n11_0
    jmp t0n1_1
    jmp t0n2_1
    jmp t0n3_0
t0n0_0:
    set x, 0
    jmp t0v0
t0n3_0:
    set x, 3
    jmp t0v0
t0n5_0:
    set x, 5
    jmp t0v0
t0n6_0:
    set x, 6
    jmp t0v0
t0n8_0:
    set x, 8
    jmp t0v0
t0n11_0:
    set x, 11
t0v0:
    set flag, 5
    ljmp result
t0n1_1:
    set x, 1
    jmp t0v1
t0n2_1:
    set x, 2
    jmp t0v1
t0n7_1:
    set x, 7
    jmp t0v1
t0n9_1:
    set x, 9
t0v1:
    set flag, 6
    ljmp result
t0n1_any:
    set x, 1
    jmp t0vany
t0n2_any:
    set x, 2
    jmp t0vany
t0n3_any:
    set x, 3
t0vany:
    ljmp result

; Page 5, offset 0
; Address 1..32. The two high data bits select the page.
    nop
    jmp x--, t1v0
    jmp t1n4_1
    jmp t1n4_1
    jmp t1vany
    jmp t1n7_1
    jmp t1n13_0
    jmp t1n5_0
    jmp t1n4_1
    jmp t1n7_1
    jmp t1n6_0
    jmp t1n14_0
    jmp t1n4_1
    jmp t1n7_any
    jmp t1n7_1
    jmp t1n7_1
    jmp t1n3_0
    jmp t1n12_1
    jmp t1n6_0
    jmp t1n5_0
    jmp t1v1
    jmp t1v0
    jmp t1n1_1
    jmp t1n5_any
    jmp t1n5_0
    jmp t1n6_0
    jmp t1n6_any
    jmp t1n2_1
    jmp t1n6_0
    jmp t1n7_1
    jmp t1n6_0
    jmp t1n5_0
    jmp x--, t1v1
t1n3_0:
    set x, 3
    jmp t1v0
t1n5_0:
    set x, 5
    jmp t1v0
t1n6_0:
    set x, 6
    jmp t1v0
t1n13_0:
    set x, 13
    jmp t1v0
t1n14_0:
    set x, 14
t1v0:
    set flag, 5
    ljmp result
t1n1_1:
    set x, 1
    jmp t1v1
t1n2_1:
    set x, 2
    jmp t1v1
t1n4_1:
    set x, 4
    jmp t1v1
t1n7_1:
    set x, 7
    jmp t1v1
t1n12_1:
    set x, 12
t1v1:
    set flag, 6
    ljmp result
t1n5_any:
    set x, 5
    jmp t1vany
t1n6_any:
    set x, 6
    jmp t1vany
t1n7_any:
    set x, 7
t1vany:
    ljmp result

; Page 6, offset 0
; Address 1..32. The two high data bits select the page.
    nop
    jmp x--, t2v0
    jmp t2n10_1
    jmp t2n9_1
    jmp t2n8_0
    jmp t2n9_1
    jmp t2n13_0
    jmp t2n9_any
    jmp t2n9_1
    jmp t2n10_1
    jmp t2vany
    jmp t2n14_0
    jmp t2n10_1
    jmp t2n11_0
    jmp t2n10_1
    jmp t2n9_1
    jmp t2n3_0
    jmp t2n12_1
    jmp t2n8_0
    jmp t2n8_0
    jmp t2n8_any
    jmp t2n11_0
    jmp t2n1_1
    jmp t2n9_1
    jmp t2v0
    jmp t2n11_0
    jmp t2v1
    jmp t2n2_1
    jmp t2n8_0
    jmp t2n11_any
    jmp t2n11_0
    jmp t2n11_0
    jmp x--, t2v1
t2n3_0:
    set x, 3
    jmp t2v0
t2n8_0:
    set x, 8
    jmp t2v0
t2n11_0:
    set x, 11
    jmp t2v0
t2n13_0:
    set x, 13
    jmp t2v0
t2n14_0:
    set x, 14
t2v0:
    set flag, 5
    ljmp result
t2n1_1:
    set x, 1
    jmp t2v1
t2n2_1:
    set x, 2
    jmp t2v1
t2n9_1:
    set x, 9
    jmp t2v1
t2n10_1:
    set x, 10
    jmp t2v1
t2n12_1:
    set x, 12
t2v1:
    set flag, 6
    ljmp result
t2n8_any:
    set x, 8
    jmp t2vany
t2n9_any:
    set x, 9
    jmp t2vany
t2n11_any:
    set x, 11
t2vany:
    ljmp result

; Page 7, offset 0
; Address 1..32. The two high data bits select the page.
    nop
    jmp t3n12_1
    jmp t3n13_0
    jmp t3n14_0
    jmp t3v1
    jmp t3n13_0
    jmp t3n13_any
    jmp t3n9_1
    jmp t3n13_0
    jmp t3n14_0
    jmp t3v1
    jmp t3n14_any
    jmp t3n14_0
    jmp t3n7_1
    jmp x--, t3v0
    jmp x--, t3v0
    jmp x--, t3v1
    jmp t3n12_any
    jmp t3n12_1
    jmp t3n12_1
    jmp t3n8_0
    jmp t3n12_1
    jmp t3n13_0
    jmp t3n5_0
    jmp t3n15_1
    jmp t3n12_1
    jmp t3n6_0
    jmp t3n14_0
    jmp t3n15_1
    jmp t3n11_0
    jmp t3n15_1
    jmp t3v1
    jmp x--, t3vany
t3n5_0:
    set x, 5
    jmp t3v0
t3n6_0:
    set x, 6
    jmp t3v0
t3n8_0:
    set x, 8
    jmp t3v0
t3n11_0:
    set x, 11
    jmp t3v0
t3n13_0:
    set x, 13
    jmp t3v0
t3n14_0:
    set x, 14
t3v0:
    set flag, 5
    ljmp result
t3n7_1:
    set x, 7
    jmp t3v1
t3n9_1:
    set x, 9
    jmp t3v1
t3n12_1:
    set x, 12
    jmp t3v1
t3n15_1:
    set x, 15
t3v1:
    set flag, 6
    ljmp result
t3n12_any:
    set x, 12
    jmp t3vany
t3n13_any:
    set x, 13
    jmp t3vany
t3n14_any:
    set x, 14
t3vany:
    ljmp result
