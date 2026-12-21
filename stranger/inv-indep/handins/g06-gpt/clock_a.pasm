.program clock_a
.trap bad
    ljmp schedule
arm:
    wait 1 flag 0
    nop
first:
    wake flag 1
    wait 1 gpio 8
    mov y, time
start_row:
    clr flag, 6
    skip !flag 1
    jmp finished
    jmp !x, bad
    jmp pin, bad                ; initial D must be zero
    mov isr, y
    push
    mov crc, null
    in pins, 1
    mov osr, isr
    set y, 8
more_a:
    wait 0 gpio 8 timeout
    in time, 16
    push
    wait 1 gpio 8 timeout
    in time, 16
    push
    mov isr, osr
    in pins, 1
    mov osr, isr
    mov isr, null
    jmp y--, more_a

    mov y, crc
    jmp !y, even
bad:
    set flag, 2
    jmp bad
even:
    wait 0 gpio 8 timeout
    mov y, ~time
    mov isr, ~y
    push
    mov isr, osr
    push                        ; raw A row including parity
    jmp x--, gap
gap:
    ; Keep this wait continuous. B runs a timeout in parallel and
    ; flags gaps too long to constrain the rate, even across TIME wraps.
    wake flag 1
    wait 1 gpio 8
    mov isr, time
    mov crc, isr
    mov y, y + isr
    skip !flag 6
    jmp saturated
    mov isr, y
    jmp save_gap
saturated:
    set y, 3
    mov isr, y
    in null, 10
save_gap:
    push                        ; gap minus one, or 3072
    mov y, crc
    jmp start_row
finished:
    set y, 4
    mput mac.pw, y
    mput mac.wr, x              ; remaining A slots
    set y, 1
    mput mac.give, y
    set flag, 3
    ljmp merge
; Build the ordered list of possible edges. Each entry packs the
; nominal time in 10-clock units above a two-bit source (A=0 B=1 D=2).
schedule:
    set x, 16
    mov x, x + x
    mput mac.pw, x
    set x, 1
    mov osr, x
    set x, 2
    mov crc, x
    set y, 0
    ; A at 0 us
    mov isr, y
    in null, 2
    mput mac.wr, isr
    ; B at 1 us
    set x, 5
    mov y, y + x
    mov isr, y
    in osr, 2
    mput mac.wr, isr
    ; A at 6 us
    set x, 25
    mov y, y + x
    mov isr, y
    in null, 2
    mput mac.wr, isr
    ; B at 11 us
    set x, 25
    mov y, y + x
    mov isr, y
    in osr, 2
    mput mac.wr, isr
    ; D at 11.6 us
    set x, 3
    mov y, y + x
    mov isr, y
    in crc, 2
    mput mac.wr, isr
    ; A at 12 us
    set x, 2
    mov y, y + x
    mov isr, y
    in null, 2
    mput mac.wr, isr
    ; A at 18 us
    set x, 30
    mov y, y + x
    mov isr, y
    in null, 2
    mput mac.wr, isr
    ; D at 20.6 us
    set x, 13
    mov y, y + x
    mov isr, y
    in crc, 2
    mput mac.wr, isr
    ; B at 21 us
    set x, 2
    mov y, y + x
    mov isr, y
    in osr, 2
    mput mac.wr, isr
    ; D at 23.6 us
    set x, 13
    mov y, y + x
    mov isr, y
    in crc, 2
    mput mac.wr, isr
    ; A at 24 us
    set x, 2
    mov y, y + x
    mov isr, y
    in null, 2
    mput mac.wr, isr
    ; A at 30 us
    set x, 30
    mov y, y + x
    mov isr, y
    in null, 2
    mput mac.wr, isr
    ; B at 31 us
    set x, 5
    mov y, y + x
    mov isr, y
    in osr, 2
    mput mac.wr, isr
    ; D at 35.6 us
    set x, 23
    mov y, y + x
    mov isr, y
    in crc, 2
    mput mac.wr, isr
    ; A at 36 us
    set x, 2
    mov y, y + x
    mov isr, y
    in null, 2
    mput mac.wr, isr
    ; D at 40.6 us
    set x, 23
    mov y, y + x
    mov isr, y
    in crc, 2
    mput mac.wr, isr
    ; B at 41 us
    set x, 2
    mov y, y + x
    mov isr, y
    in osr, 2
    mput mac.wr, isr
    ; A at 42 us
    set x, 5
    mov y, y + x
    mov isr, y
    in null, 2
    mput mac.wr, isr
    ; D at 47.6 us
    set x, 28
    mov y, y + x
    mov isr, y
    in crc, 2
    mput mac.wr, isr
    ; A at 48 us
    set x, 2
    mov y, y + x
    mov isr, y
    in null, 2
    mput mac.wr, isr
    ; B at 51 us
    set x, 15
    mov y, y + x
    mov isr, y
    in osr, 2
    mput mac.wr, isr
    ; A at 54 us
    set x, 15
    mov y, y + x
    mov isr, y
    in null, 2
    mput mac.wr, isr
    ; D at 59.6 us
    set x, 28
    mov y, y + x
    mov isr, y
    in crc, 2
    mput mac.wr, isr
    ; A at 60 us
    set x, 2
    mov y, y + x
    mov isr, y
    in null, 2
    mput mac.wr, isr
    ; B at 61 us
    set x, 5
    mov y, y + x
    mov isr, y
    in osr, 2
    mput mac.wr, isr
    ; A at 66 us
    set x, 25
    mov y, y + x
    mov isr, y
    in null, 2
    mput mac.wr, isr
    ; B at 71 us
    set x, 25
    mov y, y + x
    mov isr, y
    in osr, 2
    mput mac.wr, isr
    ; D at 71.6 us
    set x, 3
    mov y, y + x
    mov isr, y
    in crc, 2
    mput mac.wr, isr
    ; A at 72 us
    set x, 2
    mov y, y + x
    mov isr, y
    in null, 2
    mput mac.wr, isr
    ; A at 80 us
    set x, 30
    mov y, y + x
    mov isr, y
    in null, 2
    mput mac.wr, isr
    ; D at 80.6 us
    set x, 13
    mov y, y + x
    mov isr, y
    in crc, 2
    mput mac.wr, isr
    ; B at 81 us
    set x, 2
    mov y, y + x
    mov isr, y
    in osr, 2
    mput mac.wr, isr
    ; D at 83.6 us
    set x, 13
    mov y, y + x
    mov isr, y
    in crc, 2
    mput mac.wr, isr
    ; A at 84 us
    set x, 2
    mov y, y + x
    mov isr, y
    in null, 2
    mput mac.wr, isr
    ; A at 90 us
    set x, 30
    mov y, y + x
    mov isr, y
    in null, 2
    mput mac.wr, isr
    ; B at 91 us
    set x, 5
    mov y, y + x
    mov isr, y
    in osr, 2
    mput mac.wr, isr
    ; D at 95.6 us
    set x, 23
    mov y, y + x
    mov isr, y
    in crc, 2
    mput mac.wr, isr
    ; A at 96 us
    set x, 2
    mov y, y + x
    mov isr, y
    in null, 2
    mput mac.wr, isr
    ; D at 100.6 us
    set x, 23
    mov y, y + x
    mov isr, y
    in crc, 2
    mput mac.wr, isr
    ; B at 101 us
    set x, 2
    mov y, y + x
    mov isr, y
    in osr, 2
    mput mac.wr, isr
    ; A at 102 us
    set x, 5
    mov y, y + x
    mov isr, y
    in null, 2
    mput mac.wr, isr
    ; D at 107.6 us
    set x, 28
    mov y, y + x
    mov isr, y
    in crc, 2
    mput mac.wr, isr
    ; A at 108 us
    set x, 2
    mov y, y + x
    mov isr, y
    in null, 2
    mput mac.wr, isr
    ; B at 111 us
    set x, 15
    mov y, y + x
    mov isr, y
    in osr, 2
    mput mac.wr, isr
    ; A at 114 us
    set x, 15
    mov y, y + x
    mov isr, y
    in null, 2
    mput mac.wr, isr
    ; D at 115 us
    set x, 5
    mov y, y + x
    mov isr, y
    in crc, 2
    mput mac.wr, isr
    mov isr, ~null
    mput mac.wr, isr
    set x, 16
    mov isr, null
    ljmp arm

merge:
    wait 1 flag 5               ; D has saved the end of its DMA stream
    set x, 13
    mput mac.pw, x
    set y, 0
    mput mac.wr, y
frame:
    set x, 13
    mput mac.rd, x
    set x, 5
    mget y, mac.rdq
    mput mac.rd, x
    mget x, mac.rdq
    ljmp x!=y, new_frame
    ljmp done
new_frame:
    set x, 24
    mov isr, x
    in null, 3
    mov y, y + isr
    mput mac.rd, y
    set x, 14
    mget osr, mac.rdq           ; D transition mask, MSB first
    mput mac.pw, x
    set y, 16
    mov y, y + y
    mput mac.wr, y              ; schedule starts at 32
    set y, 20
    mov isr, y
    in null, 2
    mput mac.pw, isr            ; event list starts at 80
event:
    set x, 14
    mput mac.rd, x
    mget y, mac.rdq
    mput mac.inc, x
    mput mac.rd, y
    mget y, mac.rdq
    mov x, ~y
    ljmp !x, end_list
    mov crc, osr
    mov osr, y
    out null, 4
    out isr, 10                 ; nominal time
    out x, 2                    ; source
    mov osr, crc
    set y, 2
    ljmp x!=y, clock_edge
    out x, 1
    ljmp !x, event              ; D didn't change here
    set x, 8
    mput mac.rd, x
    set y, 9
    mget x, mac.rdq
    mput mac.rd, y
    mget y, mac.rdq
    skip x!=y
    jmp missing
    set x, 8
    ljmp append
missing:
    ljmp bad
clock_edge:
    set y, 6
    mov x, x + y
append:
    mput mac.wr, isr
    mput mac.rd, x
    mget y, mac.rdq
    mput mac.inc, x
    mput mac.rd, y
    mget isr, mac.rdq
    mput mac.wr, isr            ; measured timestamp
    ljmp event

end_list:
    mov isr, ~null
    mput mac.wr, isr
    ; A's extra words are the row and the gap. B has just the row.
    set x, 6
    mput mac.inc, x
    mput mac.rd, x
    mget y, mac.rdq
    mput mac.inc, x
    mput mac.rd, y
    set x, 12
    mget y, mac.rdq
    mput mac.pw, x
    mput mac.wr, y
    set x, 7
    mput mac.inc, x
    set x, 13
    mput mac.inc, x
    set x, 2
    mput mac.give, x
    set flag, 6
    wait 1 flag 5
    ljmp frame
done:
    set x, 8
    mput mac.rd, x
    set x, 9
    mget y, mac.rdq
    mput mac.rd, x
    mget x, mac.rdq
    ljmp x!=y, bad              ; extra D edges
    set flag, 7
halt:
    jmp halt
