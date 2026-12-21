; TALLYHOP answerer, engine 1. At start: builds the tables in the packet RAM
; (map: answer.pasm), gives the MAC to engine 0 and sets flag 3. Then:
; raises flag 1 for every run on LINE (pin 0) shorter than about 75 clocks.
; No valid run is shorter than 80, and engine 0 is busy for up to 61 clocks
; after an edge, so alone it could miss a glitch.
; CLKDIV 0, TIMEOUT 71. It never drives a pin.
.program watch
.trap long

; ---- once at start: the tables ----
    clr flag, 4
    set x, 0                ; 0-4: 100 160 220 280 340
    mput mac.pw, x
    mov isr, null
    set x, 1
    in x, 5
    set x, 28
    in x, 5                 ; 60
    set x, 25
    mov x, x + x
    mov x, x + x            ; 100
    set y, 4
len:
    mput mac.wr, x
    mov x, x + isr
    jmp y--, len
    mput mac.wr, y          ; 5: anything
    mov isr, null           ; 6-10: 256 64 16 4 1
    set x, 8
    in x, 5
    in null, 5
    mput mac.wr, isr
    set x, 16
    mov x, x + x
    mov x, x + x
    mput mac.wr, x
    set x, 16
    mput mac.wr, x
    set x, 4
    mput mac.wr, x
    set x, 1
    mput mac.wr, x
    mov isr, null           ; 11: log pointer 160
    set x, 5
    in x, 5
    in null, 5
    mput mac.wr, isr
    set x, 0
    mput mac.wr, x          ; 12: no requests yet
    set x, 16               ; 32-37: the NO runs
    mov x, x + x
    mput mac.pw, x
    mov isr, null           ; 900 = 28 4
    set x, 28
    in x, 5
    set x, 4
    in x, 5
    mput mac.wr, isr
    mput mac.rd, x
    mget y, mac.rdq
    mput mac.wr, y          ; 340
    set x, 1
    mput mac.rd, x
    mget x, mac.rdq
    mput mac.wr, x          ; 160
    mput mac.wr, y          ; 340
    set x, 0
    mput mac.rd, x
    mget y, mac.rdq
    mput mac.wr, y          ; 100
    mput mac.wr, x          ; 0
    mov isr, null           ; 38: 700 = 21 28
    set x, 21
    in x, 5
    set x, 28
    in x, 5
    mput mac.wr, isr
    mov isr, null           ; 49: 0
    set x, 1
    in x, 5
    set x, 17
    in x, 5
    mput mac.pw, isr
    set x, 0
    mput mac.wr, x
    mov isr, null           ; 64: 1
    set x, 2
    in x, 5
    in null, 5
    mput mac.pw, isr
    set x, 1
    mput mac.wr, x
    mov isr, null           ; 251 = 7 27
    set y, 7
    in y, 5
    set y, 27
    in y, 5
    mov crc, isr            ; V = modulus
    set y, 31
    mov y, y + y
    mov osr, y              ; from address 62 down
    set y, 6
    ljmp powers
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page

; ---- RAM[OSR], RAM[OSR-1] ...: 37^0, 37^1 ... mod V, Y + 1 words ----
powers:
    set x, 1
power:                      ; X = value, Y = words left, OSR = address
    mput mac.mula, x
    mov isr, x
    mov x, osr
    mput mac.pw, x
    mput mac.wr, isr
    mov isr, y
    set y, 0
    mov y, ~y
    mov x, x + y
    mov osr, x              ; next address
    set x, 18
    mov x, x + x
    set y, 1
    mov x, x + y            ; 37
    mput mac.mul, x
    mget x, mac.acc0
    mov y, crc
reduce:
    skip x>=y
    jmp reduced
    mov y, ~y
    mov x, x + y
    set y, 1
    mov x, x + y            ; X -= modulus
    mov y, crc
    jmp reduce
reduced:
    mov y, isr
    jmp y--, power
    skip !flag 4
    jmp ready
    set flag, 4
    mov isr, null           ; 1021 = 31 29
    set y, 31
    in y, 5
    set y, 29
    in y, 5
    mov crc, isr
    mov isr, null           ; from address 143 = 4 15 down
    set y, 4
    in y, 5
    set y, 15
    in y, 5
    mov osr, isr
    set y, 31
    jmp powers
ready:
    set x, 0
    mput mac.give, x        ; the MAC is engine 0's from here on
    set flag, 3
    ljmp watch
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page

; ---- the watcher ----
watch:
    wait 1 pin 0
high:
    wait 0 pin 0 timeout
    set flag, 1             ; short high run
low:
    wait 1 pin 0 timeout
    set flag, 1             ; short low run
    jmp high
long:
    jmp pin, long_high
    wait 1 pin 0
    jmp high
long_high:
    wait 0 pin 0
    jmp low
