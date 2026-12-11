; SIG engine 0: drives SIG (pin 9, set_base 9) in the CLK cycles with an
; even index (0, 2, 4, ...). Engine 2 sets flag S exactly 6 clocks before
; the CLK rising edge of each such cycle; SIG rises d clocks after that
; edge and falls H = P/2 clocks after its own rise (so d clocks after the
; CLK falling edge).
; Stream (autopull, 16-bit words, packet RAM -> DMA channel 0 -> TX FIFO):
;   P_lo, (n<<8)|P_hi, d0_lo, d0_hi, d1_lo, d1_hi, ..., padding
; Every delay of the message is read; engine 1's are discarded.
; Registers while a burst runs:
;   ISR = H_lo - 5  (lo part of the SIG high time)
;   CRC = H_hi      (65536-clock chunks of the high time)
;   X/Y = lo/hi of the delay of the next own cycle (prefetched)
.program sig0
.define S 0
.define M 2
.define R 4
.wrap_target
top:
    wake flag M            ; a new message (header) also ends the wait
    wait 1 flag S          ; completes at tick a = t - 5
    skip !flag M           ; a+1
    jmp hdr                ; a+2 (cancelled unless a new message)
L1: jmp x--, L1            ; a+3 .. a+3+lo
    jmp !y, R1             ; a+4+lo
    jmp y--, K1            ; one 65536-clock chunk: 5 ticks here + 65531
K1: set x, 5
    mov x, ~x
    jmp L1
R1: set pins, 1            ; a+5+d = t+d : SIG rises
    mov x, isr
    mov y, crc
L2: jmp x--, L2
    jmp !y, F1
    jmp y--, K2
K2: set x, 5
    mov x, ~x
    jmp L2
F1: set pins, 0            ; rise + H : SIG falls
    out null, 16           ; discard engine 1's delay (or padding)
    out null, 16
    out x, 16              ; prefetch the next own delay (or padding)
    out y, 16
.wrap
hdr:
    clr flag, M
    out isr, 16            ; ISR = P_lo
    out null, 13           ; n and zeros
    out y, 2               ; Y = P_hi[2:1] = H_hi
    out x, 1               ; X = P_hi[0]
    in x, 1                ; ISR = (P_lo >> 1) | P_hi[0] << 15 = H_lo  (IN_RIGHT)
    mov crc, y             ; CRC = H_hi
    mov x, isr
    set y, 4
    mov y, ~y              ; Y = -5
    mov x, x + y
    mov isr, x             ; ISR = H_lo - 5
    out x, 16              ; first own delay: d0
    out y, 16
    set flag, R             ; ready for this message
    jmp top
