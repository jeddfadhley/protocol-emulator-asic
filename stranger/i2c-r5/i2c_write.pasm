; I2C controller, write transfers only (Standard-mode, 100 kHz).
; Engine config (handin.py): CLKDIV 19 -> 1 tick = 20 clocks = 400 ns at 50 MHz.
;   side-set (1 bit, pindirs) = SCL, pin 0: side 1 pulls SCL low, side 0 releases it.
;   OUT_BASE = SET_BASE = 1 (count 1) = SDA: pindir 1 pulls SDA low, 0 releases it.
;   PIN_OUT stays 0, so a line is only ever pulled low or released (open drain).
; One SCL bit cell = 13 ticks low (5.2 us) + 12 ticks high (4.8 us) = 500 clocks (10 us).
; Host words per message: n (= len(data)), addr, then one word per data byte.
.program i2c_write
.side_set 1 pindirs
.wrap_target
start:
    pull block       side 0        ; n: the number of data bytes (bus idle, SCL released)
    mov y, osr       side 0        ; Y = data bytes still to send
    pull block       side 0        ; the 7-bit address
    mov isr, null    side 0
    in osr, 7        side 0
    in null, 1       side 0        ; ISR = addr << 1 | 0   (R/W = 0: write)
    mov osr, ~isr    side 0        ; SDA pindir = inverted bit (1 = pull low)
    out null, 8      side 0        ; address byte now in OSR[15:8]
    set x, 7         side 0
    set pindirs, 1   side 0 [11]   ; START: SDA falls while SCL high; tHD;STA = 12 ticks (4.8 us)
bit:
    out pindirs, 1   side 1 [12]   ; SCL falls, SDA takes the bit on the same clock; low 13 ticks
    jmp x--, bit     side 0 [11]   ; SCL high 12 ticks
    ; 9th (ACK) clock: release SDA at the falling edge; the target pulls it low
    set pindirs, 0   side 1 [8]
    jmp !y, last     side 1
    pull block       side 1        ; next data byte (a stall here only lengthens SCL low)
    mov osr, ~osr    side 1
    out null, 8      side 1        ; 13 ticks low in all
    set x, 7         side 0 [10]
    jmp y--, bit     side 0        ; 12 ticks high (Y != 0 here, so this always jumps)
last:
    nop              side 1 [2]    ; 13 ticks low
    nop              side 0 [11]   ; ACK clock high, 12 ticks
    set pindirs, 1   side 1 [12]   ; SCL falls, SDA pulled low; low 13 ticks
    nop              side 0 [11]   ; SCL rises; tSU;STO = 12 ticks (4.8 us)
    set pindirs, 0   side 0 [15]   ; STOP: SDA rises while SCL high; then 16+ ticks of tBUF
.wrap
