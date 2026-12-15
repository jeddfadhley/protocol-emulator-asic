; 1-Wire bus master, writes only (standard speed).
; CLKDIV 249: one tick = 250 clocks = 5 us at 50 MHz.
; Pin 0 is open drain: PIN_OUT[0] = 0, side-set drives PINDIRS (1 = pull low).
; Host feeds per message: one word = number of bits - 1, then the bytes
; packed two per word (first byte in bits 7:0), shifted out LSB first
; (OUT_RIGHT, autopull at 16).
.program onewire_tx
.side_set 1 pindirs
.wrap_target
msg:
    pull block          side 0          ; header (a stall here = bus idle, released)
    out x, 16           side 0          ; X = bits - 1
    set y, 24           side 1          ; reset low: 1 + 25*4 = 101 ticks = 505 us
rst_lo:
    jmp y--, rst_lo     side 1 [3]
    set y, 24           side 0          ; release: 101 ticks; the presence pulse comes here
rst_hi:
    jmp y--, rst_hi     side 0 [3]
bitloop:
    out y, 1            side 0          ; next bit (autopull; a stall only lengthens recovery)
    jmp !y, zero        side 1          ; falling edge of the slot
    nop                 side 0 [11]     ; write 1: low 1 tick = 5 us, then released
    jmp x--, bitloop    side 0          ; slot = 15 ticks = 75 us
    jmp msg             side 0
zero:
    nop                 side 1 [11]     ; write 0: low 13 ticks = 65 us
    jmp x--, bitloop    side 0          ; released 2 ticks = 10 us before the next slot
.wrap
