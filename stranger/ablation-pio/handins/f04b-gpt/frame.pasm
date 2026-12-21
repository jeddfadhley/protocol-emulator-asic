.program frame
.side_set 2
; Request a step with flag 1. Pins 4:3 = 11 opening, 10 F, 01 R.
; Pin 2 reports parked. Byte bus bits 0..7 shift out first, then tag.
.wrap_target
    wait 1 flag 0       side 0
    mov osr, pins       side 0
    set y, 2            side 0
    set x, 3            side 0
opening:
    set flag, 1         side 3
    wait 0 flag 1       side 3
    jmp x--, opening    side 3
    jmp bitloop         side 0
load:
    wait 1 flag 0       side 0
    mov osr, pins       side 0
bitloop:
    out x, 1            side 0
    jmp !x, zero        side 0
one:
    set y, 2            side 2
    set flag, 1         side 2
    wait 0 flag 1       side 2
    jmp advance         side 0
zero:
    set flag, 1         side 1
    wait 0 flag 1       side 1
    jmp y--, advance    side 0
    jmp one             side 0   ; stuff even if OSR reached threshold
advance:
    jmp !osre, bitloop  side 0
    out x, 1            side 0   ; check tag
    jmp !x, load        side 0
    set x, 3            side 0
closing:
    set flag, 1         side 1
    wait 0 flag 1       side 1 [4]   ; let the new parked bit settle
    jmp x--, closing    side 0
park:
    jmp pin, done       side 0
    set flag, 1         side 2
    wait 0 flag 1       side 2 [4]
    jmp park            side 0
done:
    set flag, 2         side 0
.wrap
