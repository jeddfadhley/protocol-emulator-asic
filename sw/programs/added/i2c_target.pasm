.program i2c_target
; I2C target (device) with a 7-bit address: the chip is the part a
; controller talks to. Rate-independent: it follows SCL, tested at
; 100 kHz and 400 kHz. It never stretches SCL: it changes SDA at most 26
; clocks after SCL falls (0.52 us at 50 MHz), within the 1.3 us of a
; Fast-mode SCL low time.
;
; Pins: SDA = in_base + 0 = out_base = set_base, SCL = in_base + 1 = jmp_pin.
; Open drain, as i2c_master: PIN_OUT stays 0 for SDA and the program
; drives its direction (1 = pull low). SCL is only read.
; Config: CLKDIV = 0, set_count = 1, out_count = 1, pull_thresh = 8,
; shift left, no autopush or autopull, Y = 128 + the 7-bit address.
;
; RX words to the host: on an address match, 0x100 + the address byte
; (address << 1 | R/W); then, for a write, one word per byte received.
; The address and each written byte are ACKed while the RX FIFO has room
; and NACKed when it is full. A read sends bytes from the TX FIFO (the byte in bits 15-8), or
; 0xFF when it is empty, until the controller NACKs. Another address is
; ignored (no ACK) until the next START. A START or STOP is caught on any
; bit. After SCL falls, SDA changes no sooner than HOLD + 6 clocks
; (UM10204: a device holds SDA at least 300 ns past SCL falling).
.define HOLD 16                 ; 22 clocks: 440 ns at 50 MHz, 333 ns at 66 MHz
idle:
    wait 1 pin 0                ; SDA high
    wait 0 pin 0                ; SDA falls
    jmp pin, start              ; while SCL is high: a START
    jmp idle
start:
    set x, 1
    mov isr, x                  ; marker bit 8 of the address word
    mov osr, null
    out null, 1                 ; bit count 1: 7 address bits to come
    wait 0 pin 1                ; SCL falls: the START is over
abit:
    wait 1 pin 1                ; SCL rises
    in pins, 1                  ; sample SDA
    wake !pin                   ; SCL falling also ends the next wait
    wait any edge 0             ; SDA moves while SCL is high
    jmp pin, cond               ; SCL still high: a START or a STOP
    out null, 1
    jmp !osre, abit
    mov x, isr
    jmp x!=y, idle              ; another device: stay off the bus
    wait 1 pin 1                ; the R/W bit
    in pins, 1
    wake !pin
    wait any edge 0
    jmp pin, cond
    mov x, isr                  ; bit 0 = R/W; X keeps it through a write
ack:
    nop [HOLD]
    skip rxfull                 ; RX FIFO full: NACK
    set pindirs, 1              ; ACK
    push noblock                ; the address word or the byte, to the host
    wait 1 pin 1
    wait 0 pin 1
    nop [HOLD]
    skip !xodd
    jmp rd                      ; a read
wr:
    set pindirs, 0              ; release SDA
    mov osr, null               ; 8 bits to come
wbit:
    wait 1 pin 1
    in pins, 1
    wake !pin
    wait any edge 0
    jmp pin, cond
    out null, 1
    jmp !osre, wbit
    jmp ack
rd:
    mov x, ~null
    pull noblock                ; the next byte, or 0xFFFF when the TX FIFO is empty
    mov osr, ~osr               ; a 1 in the direction pulls SDA low
rbit:
    out pindirs, 1              ; SDA: the next bit
    wait 1 pin 1
    wait 0 pin 1
    nop [HOLD]
    jmp !osre, rbit
    set pindirs, 0              ; release SDA for the controller's ACK
    wait 1 pin 1
    mov x, pins                 ; bit 0 = SDA: 0 = ACK, 1 = NACK
    wait 0 pin 1
    nop [HOLD]
    skip xodd
    jmp rd                      ; ACK: another byte
    jmp idle                    ; NACK: a STOP or repeated START follows
cond:
    mov x, pins                 ; bit 0 = SDA
    skip xodd                   ; SDA high: a STOP
    jmp start                   ; SDA low: a repeated START
    jmp idle
