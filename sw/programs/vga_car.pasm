.program vga_car
; Engine 2 with vga_sync and vga_scene: a car seen from behind, drawn over
; the road. Each line of the car is 44 cells of 4 pixels (8 clocks), mirrored
; about pixel 320: a cell is ink (black, or the light colour on a light row)
; or clear. A clear cell writes the road colour and then leaves the pins to
; vga_scene, so the centre line shows through clear cells.
;
; CLKDIV = 0. Config: out_base = 0, out_count = 8, pull_thresh = 11, no
; autopull. Y = the road colour (wire byte). MAC owner = engine 2.
; Engine 2 beats engines 0 and 1 in the same clock, but pins hold their last
; value: so the car must stay inside the road surface, and where vga_scene
; changes colour inside an ink cell (the centre line: pixels 319 and 321) this
; program writes the cell again in that clock.
;
; Packet RAM, read through the MAC unit (mac.bias reads 2 words, PA += 2):
;   words 0-5: [first car line - 1, 0, 0, 0, 0, 0]
;   then one 6-word record per car row (4 lines each), from word 6:
;     [ink byte, L1, L2, 0, R1, R2]: L1 = cells 0-10 and L2 = cells 11-21
;     of the left half, R1 = cells 20-10 and R2 = cells 9-0 of the right half
;     (counted from the centre, so the same bits mirrored), then one clear
;     cell that puts the road back; cells in the top 11 bits, 1 = ink.
;     The right half's cell 21 is the left half's cell 21 (the centre).
;   a record with ink byte 0 ends the car.
; The car's left edge is pixel 232 (CAR_DELAY sets it).

.define LINE2 2
.define FRAME 4
.define CAR_DELAY 31

; ---- page 0: one car line, 8 clocks a cell, every write at a cell's start ----
    ljmp frame
ic1:
    out x, 1
    jmp !x, cw1       [2]
iw1:
    mov pins, isr       [2]
    jmp !osre, ic1
    mov osr, crc
    out x, 1
    jmp !x, cw2       [1]
    mov pins, isr       [2]
    jmp ic2
cc1:
    out x, 1
    jmp x--, iw1      [2]
cw1:
    mov pins, y         [2]
    jmp !osre, cc1
    mov osr, crc
    out x, 1
    jmp !x, cw2       [1]
    mov pins, isr       [2]
    jmp ic2
ic2:
    out x, 1
    jmp !x, cw2       [2]
iw2:
    mov pins, isr       [2]
    jmp !osre, ic2
    mget osr, mac.acc0          ; R1 (the left half's cell 21 was ink)
    nop
    mov pins, isr               ; again in the centre line's clock (pixel 319)
    out x, 1
    nop                 [1]
    mov pins, isr               ; again in the road's clock (pixel 321)
mid:
    jmp !x, cw3         [4]
    mov pins, isr       [2]
    jmp ic3
cc2:
    out x, 1
    jmp x--, iw2      [2]
cw2:
    mov pins, y         [2]
    jmp !osre, cc2
    mget osr, mac.acc0          ; R1 (cell 21 clear: the centre line shows)
    out x, 1
    jmp mid             [4]
ic3:
    out x, 1
    jmp !x, cw3       [2]
iw3:
    mov pins, isr       [2]
    jmp !osre, ic3
    mget osr, mac.acc1
    out x, 1
    ljmp !x, cw4                ; page + jmp: 2 ticks
    mov pins, isr       [1]
    ljmp ic4
cc3:
    out x, 1
    jmp x--, iw3      [2]
cw3:
    mov pins, y         [2]
    jmp !osre, cc3
    mget osr, mac.acc1
    out x, 1
    ljmp !x, cw4                ; page + jmp: 2 ticks
    mov pins, isr       [1]
    ljmp ic4
    nop                         ; (fills page 0)
    nop

; ---- page 1: the right half's last word, the frame, each line's set-up ----
ic4:
    out x, 1
    jmp !x, cw4       [2]
iw4:
    mov pins, isr       [2]
    jmp !osre, ic4
    jmp setup
cc4:
    out x, 1
    jmp x--, iw4      [2]
cw4:
    mov pins, y         [2]
    jmp !osre, cc4
    jmp setup

frame:
    wait 1 flag FRAME
    clr flag, LINE2             ; stale from the last lines of the frame
    set x, 2
    mput mac.cfg, x             ; RES = ACC >> 2
    set x, 4
    mput mac.mula, x            ; A = the line index, from 4 (row record 1)
    set x, 0
    mput mac.pa, x
    mput mac.bias, x
    mget x, mac.acc0            ; the first car line - 1
skipl:
    wait 1 flag LINE2
    jmp x--, skipl
setup:
    set x, 1
    mput mac.mul, x             ; ACC = A = idx
    mget x, mac.acc0
    mov crc, x
    mget x, mac.res             ; idx / 4 = the row (+ 1)
    mput mac.mula, x
    set x, 6
    mput mac.mul, x             ; ACC = 6 row: the record's address
    mget x, mac.acc0
    mput mac.pa, x
    set x, 1
    mov isr, x
    mov x, crc
    mov x, x + isr
    mput mac.mula, x            ; A = idx + 1
    set x, 0
    mput mac.bias, x            ; (ink, L1)
    mget isr, mac.acc0
    mget osr, mac.acc1
    mput mac.bias, x            ; (L2, 0)
    mget x, mac.acc0
    mov crc, x
    set x, 0
    mput mac.bias, x            ; (R1, R2) wait in the MAC
    mov x, isr
    jmp !x, frame               ; the end record
    set x, CAR_DELAY
    wait 1 flag LINE2
dly:
    jmp x--, dly        [15]
    nop                 [7]
    ljmp ic1
