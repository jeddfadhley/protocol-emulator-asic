; Engine 0, one clock per tick. TX words are N, d0, d1, ... in bits 7:0.
; Engine 1 clears BIT before each request and samples it >=20 clocks
; after setting NEXT. Only ones need a response.
.program bits
.define FRAME 0
.define NEXT  1
.define BIT   2
.define DONE  3
.define FIN   4

.wrap_target
    pull
    mov y, osr          ; number of payload bytes still to pull
    mov isr, ~null
    in null, 8
    mov crc, isr        ; left-justified initial value 0xff00

    out null, 8         ; discard unused half word, no CRC step
    out null, 1         ; feed high nibble of N to CRC only
    out null, 1
    out null, 1
    out null, 1
    set flag, FRAME
data_bit:
    wait 1 flag NEXT
    out x, 1            ; MSB first, CRC_OUT steps on each bit
    skip !xodd
    set flag, BIT
    jmp !osre, data_bit
    jmp y--, more_data

    mov osr, crc        ; snapshot before shifting any check bits
    set y, 7
check_bit:
    wait 1 flag NEXT
    out x, 1
    skip !xodd
    set flag, BIT
    jmp y--, check_bit
    set flag, DONE

    ; Further requests yield zeros until the pair is complete.
    wait 1 flag FIN
    clr flag, NEXT       ; discard any pending padding request
    clr flag, DONE
    push                ; one completion token for the host
.wrap

more_data:
    pull
    out null, 8
    jmp data_bit
