; AM2302 / DHT22 sensor side, engine 0, SDA = uio pin 0 (open drain).
; Config (handin.py): CLKDIV 49 -> 1 tick = 50 clocks = 1 us at 50 MHz;
; SET_BASE 0, SET_COUNT 1; PIN_OUT[0] stays 0, so "set pindirs, 1" pulls
; SDA low and "set pindirs, 0" releases it. CRC unit off (CRC_IN/OUT = 0):
; the CRC register is only used as a 16-bit store.
; Host pushes two words per message: rh, and t as a 16-bit two's
; complement word. All protocol work (sign-magnitude, checksum, bits,
; timing) is done here.
.program am230x
.wrap_target
top:
    pull block              ; OSR = rh
    mov isr, osr            ; ISR = rh (kept)
    out x, 8                ; X = rh[15:8]
    out y, 8                ; Y = rh[7:0]
    mov x, x + y
    mov crc, x              ; CRC = hi(rh) + lo(rh)
    pull block              ; OSR = t (two's complement)
    mov x, osr
    skip xneg
    jmp conv_done           ; t >= 0: already sign-magnitude
    mov x, ~x
    set y, 1
    mov x, x + y            ; X = -t (magnitude, 1..32767)
    mov y, ::y              ; Y = 0x8000
    mov x, x + y            ; X = 0x8000 | magnitude
conv_done:                  ; X = temperature field
    mov osr, x
    out y, 8
    mov y, y + crc
    mov crc, y
    out y, 8
    mov y, y + crc          ; Y[7:0] = check byte
    mov osr, isr            ; OSR = rh, 16 bits to send
    in y, 8
    in null, 8              ; ISR = check << 8
    mov crc, isr            ; CRC = check << 8 (third word)
    mov isr, x              ; ISR = temperature (second word)
    set x, 8
    set y, 31
    mov y, y + x            ; Y = 39: 40 bits
    wait 0 gpio 0           ; host start signal (low)...
    wait 1 gpio 0           ; ... and its release
    nop [31]                ; Tgo ~ 32 us
    set pindirs, 1 [31]     ; Trel: 80 us low
    nop [31]
    nop [15]
    set pindirs, 0 [31]     ; Treh: 80 us high
    nop [31]
    nop [15]
bit:                        ; TLOW = 26 + 6 + 16 + 2 = 50 us
    set pindirs, 1 [25]
    skip !osre              ; OSR empty: next word (constant time)
    mov x, isr
    skip !osre
    mov isr, crc
    skip !osre
    mov osr, x
    out x, 1 [15]
    jmp !x, zero [1]
    set pindirs, 0 [31]     ; a 1: 70 us high (71 after the last bit)
    nop [31]
    jmp y--, bit [5]
    jmp done
zero:
    set pindirs, 0 [24]     ; a 0: 26 us high
    jmp y--, bit
done:
    set pindirs, 1 [31]     ; Ten: 50 us low
    nop [17]
    set pindirs, 0          ; release; back to top for the next message
.wrap
