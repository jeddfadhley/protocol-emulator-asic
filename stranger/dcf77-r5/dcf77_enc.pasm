.program dcf77_enc
start:
    pull block              ; first message's special field: wait for the host
    set x, 2                ; 3 s of full carrier before the lead-in mark
lead:
    wait 1 flag 3
    clr flag, 1
    set flag, 0
    jmp x--, lead
    wait 1 flag 3           ; lead-in mark (second 58 of the minute before): a 0
    set flag, 1
    clr flag, 2
    set flag, 0
    wait 1 flag 3           ; second 59 of the minute before: no mark
    clr flag, 1
    set flag, 0
    ljmp msg
.wrap_target
next:
    pull block              ; special field (14 bits)
msg:
    wait 1 flag 3           ; second 0: always 0
    set flag, 1
    clr flag, 2
    set flag, 0
    set x, 13             ; seconds 1-14: special, bit 0 first
sp:
    wait 1 flag 3
    clr flag, 2
    out y, 1                ; the bit (also fed to the parity CRC)
    jmp !y, sp_s
    set flag, 2
sp_s:
    set flag, 0
    jmp x--, sp
    pull block              ; call | A1 << 1 | cest << 2 | leap << 3
    set x, 2             ; seconds 15-17: call, A1, Z1 = cest
fl:
    wait 1 flag 3
    clr flag, 2
    out y, 1                ; the bit (also fed to the parity CRC)
    jmp !y, fl_s
    set flag, 2
fl_s:
    set flag, 0
    jmp x--, fl
    wait 1 flag 3           ; second 18: Z2 = not cest (Y still holds cest)
    set flag, 2
    jmp !y, z2
    clr flag, 2
z2:
    set flag, 0
    set x, 0             ; second 19: A2 = leap_announce
a2:
    wait 1 flag 3
    clr flag, 2
    out y, 1                ; the bit (also fed to the parity CRC)
    jmp !y, a2_s
    set flag, 2
a2_s:
    set flag, 0
    jmp x--, a2
    wait 1 flag 3           ; second 20: always 1
    set flag, 2
    set flag, 0
    mov crc, null           ; parity P1 covers seconds 21-27
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    pull block              ; seconds 21-27: minute (binary, from the host)
    set x, 9
    mov isr, ~x             ; ISR = -10
    mov x, osr              ; X = value
    set y, 0                ; Y = tens
mi_div:
    mov osr, x              ; keep the value before the subtraction
    mov x, x + isr          ; X -= 10
    skip !xneg
    jmp mi_done          ; went negative: OSR holds the ones digit
    mov y, ~y               ; Y += 1 (~, decrement, ~)
    jmp y--, mi_i
mi_i:
    mov y, ~y
    jmp mi_div
mi_done:
    mov isr, y              ; tens digit
    set x, 3             ; seconds 21-27: minute: ones, weights 1 2 4 8
mi_o:
    wait 1 flag 3
    clr flag, 2
    out y, 1                ; the bit (also fed to the parity CRC)
    jmp !y, mi_o_s
    set flag, 2
mi_o_s:
    set flag, 0
    jmp x--, mi_o
    mov osr, isr            ; tens digit to OSR
    set x, 2             ; seconds 21-27: minute: tens, weights 10 ...
mi_t:
    wait 1 flag 3
    clr flag, 2
    out y, 1                ; the bit (also fed to the parity CRC)
    jmp !y, mi_t_s
    set flag, 2
mi_t_s:
    set flag, 0
    jmp x--, mi_t
    wait 1 flag 3           ; second 28: P1: even parity
    mov x, crc              ; CRC bit 15 = XOR of the bits since the reset
    clr flag, 2
    skip !xneg
    set flag, 2
    set flag, 0
    mov crc, null           ; next parity group starts
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    pull block              ; seconds 29-34: hour (binary, from the host)
    set x, 9
    mov isr, ~x             ; ISR = -10
    mov x, osr              ; X = value
    set y, 0                ; Y = tens
ho_div:
    mov osr, x              ; keep the value before the subtraction
    mov x, x + isr          ; X -= 10
    skip !xneg
    jmp ho_done          ; went negative: OSR holds the ones digit
    mov y, ~y               ; Y += 1 (~, decrement, ~)
    jmp y--, ho_i
ho_i:
    mov y, ~y
    jmp ho_div
ho_done:
    mov isr, y              ; tens digit
    set x, 3             ; seconds 29-34: hour: ones, weights 1 2 4 8
ho_o:
    wait 1 flag 3
    clr flag, 2
    out y, 1                ; the bit (also fed to the parity CRC)
    jmp !y, ho_o_s
    set flag, 2
ho_o_s:
    set flag, 0
    jmp x--, ho_o
    mov osr, isr            ; tens digit to OSR
    set x, 1             ; seconds 29-34: hour: tens, weights 10 ...
ho_t:
    wait 1 flag 3
    clr flag, 2
    out y, 1                ; the bit (also fed to the parity CRC)
    jmp !y, ho_t_s
    set flag, 2
ho_t_s:
    set flag, 0
    jmp x--, ho_t
    wait 1 flag 3           ; second 35: P2: even parity
    mov x, crc              ; CRC bit 15 = XOR of the bits since the reset
    clr flag, 2
    skip !xneg
    set flag, 2
    set flag, 0
    mov crc, null           ; next parity group starts
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    pull block              ; seconds 36-41: day (binary, from the host)
    set x, 9
    mov isr, ~x             ; ISR = -10
    mov x, osr              ; X = value
    set y, 0                ; Y = tens
da_div:
    mov osr, x              ; keep the value before the subtraction
    mov x, x + isr          ; X -= 10
    skip !xneg
    jmp da_done          ; went negative: OSR holds the ones digit
    mov y, ~y               ; Y += 1 (~, decrement, ~)
    jmp y--, da_i
da_i:
    mov y, ~y
    jmp da_div
da_done:
    mov isr, y              ; tens digit
    set x, 3             ; seconds 36-41: day: ones, weights 1 2 4 8
da_o:
    wait 1 flag 3
    clr flag, 2
    out y, 1                ; the bit (also fed to the parity CRC)
    jmp !y, da_o_s
    set flag, 2
da_o_s:
    set flag, 0
    jmp x--, da_o
    mov osr, isr            ; tens digit to OSR
    set x, 1             ; seconds 36-41: day: tens, weights 10 ...
da_t:
    wait 1 flag 3
    clr flag, 2
    out y, 1                ; the bit (also fed to the parity CRC)
    jmp !y, da_t_s
    set flag, 2
da_t_s:
    set flag, 0
    jmp x--, da_t
    pull block              ; weekday 1-7
    set x, 2             ; seconds 42-44: weekday, binary
wd:
    wait 1 flag 3
    clr flag, 2
    out y, 1                ; the bit (also fed to the parity CRC)
    jmp !y, wd_s
    set flag, 2
wd_s:
    set flag, 0
    jmp x--, wd
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    pull block              ; seconds 45-49: month (binary, from the host)
    set x, 9
    mov isr, ~x             ; ISR = -10
    mov x, osr              ; X = value
    set y, 0                ; Y = tens
mo_div:
    mov osr, x              ; keep the value before the subtraction
    mov x, x + isr          ; X -= 10
    skip !xneg
    jmp mo_done          ; went negative: OSR holds the ones digit
    mov y, ~y               ; Y += 1 (~, decrement, ~)
    jmp y--, mo_i
mo_i:
    mov y, ~y
    jmp mo_div
mo_done:
    mov isr, y              ; tens digit
    set x, 3             ; seconds 45-49: month: ones, weights 1 2 4 8
mo_o:
    wait 1 flag 3
    clr flag, 2
    out y, 1                ; the bit (also fed to the parity CRC)
    jmp !y, mo_o_s
    set flag, 2
mo_o_s:
    set flag, 0
    jmp x--, mo_o
    mov osr, isr            ; tens digit to OSR
    set x, 0             ; seconds 45-49: month: tens, weights 10 ...
mo_t:
    wait 1 flag 3
    clr flag, 2
    out y, 1                ; the bit (also fed to the parity CRC)
    jmp !y, mo_t_s
    set flag, 2
mo_t_s:
    set flag, 0
    jmp x--, mo_t
    pull block              ; seconds 50-57: year (binary, from the host)
    set x, 9
    mov isr, ~x             ; ISR = -10
    mov x, osr              ; X = value
    set y, 0                ; Y = tens
ye_div:
    mov osr, x              ; keep the value before the subtraction
    mov x, x + isr          ; X -= 10
    skip !xneg
    jmp ye_done          ; went negative: OSR holds the ones digit
    mov y, ~y               ; Y += 1 (~, decrement, ~)
    jmp y--, ye_i
ye_i:
    mov y, ~y
    jmp ye_div
ye_done:
    mov isr, y              ; tens digit
    set x, 3             ; seconds 50-57: year: ones, weights 1 2 4 8
ye_o:
    wait 1 flag 3
    clr flag, 2
    out y, 1                ; the bit (also fed to the parity CRC)
    jmp !y, ye_o_s
    set flag, 2
ye_o_s:
    set flag, 0
    jmp x--, ye_o
    mov osr, isr            ; tens digit to OSR
    set x, 3             ; seconds 50-57: year: tens, weights 10 ...
ye_t:
    wait 1 flag 3
    clr flag, 2
    out y, 1                ; the bit (also fed to the parity CRC)
    jmp !y, ye_t_s
    set flag, 2
ye_t_s:
    set flag, 0
    jmp x--, ye_t
    nop                     ; pad: keep the next loop in one page
    nop                     ; pad: keep the next loop in one page
    wait 1 flag 3           ; second 58: P3: even parity
    mov x, crc              ; CRC bit 15 = XOR of the bits since the reset
    clr flag, 2
    skip !xneg
    set flag, 2
    set flag, 0
    mov crc, null           ; next parity group starts
    wait 1 flag 3           ; second 59: no mark (minute marker)
    clr flag, 1
    set flag, 0
.wrap
