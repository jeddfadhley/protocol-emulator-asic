.program quarun_rx
.trap trap
; ---------------- page 0 ----------------
start:
    mov x, ~null
    mput mac.mula, x              ; MAC A = -1: each macc of -1 counts +1
    jmp idle
idle:                             ; outside a frame, line low
trap:                             ; a low run reached 600 samples: the next clock
                                  ; already watches for the next frame's rising edge
    wait 1 pin 0 [3]              ; T: rising edge seen (first run of a frame)
    mov y, ~time                  ; T+4, as in the measure sequence
    ljmp W1
idlechk:                          ; frame closed; Y = ~(T+4), T = the low run's start
    mov isr, y                    ; park the time stamp
    mov x, crc
    jmp !x, crcok
    jmp fbad                      ; check byte wrong
crcok:
    mget x, mac.acc0              ; S = symbols in the body
    mov osr, x
    out y, 14                     ; Y = S >> 2 = bytes
    out x, 2                      ; X = S & 3
    jmp !x, m4ok
    jmp fbad                      ; not whole bytes
m4ok:
    mov x, y
    set y, 18
    skip x<y
    jmp fbad                      ; more than 17 bytes
    set y, 2
    skip x>=y
    jmp fbad                      ; fewer than 2 bytes
    mov osr, ~null                ; trailer 0xFFFF: good frame
    jmp fdone
fbad:
    set x, 1
    mov osr, ~x                   ; trailer 0xFFFE: bad frame
fdone:
    mov x, isr                    ; ~(T+4)
    mov x, x + time               ; X = e - 5, e = clocks since T
    mov isr, osr
    push                          ; the frame's trailer
    mov x, ~x                     ; 4 - e
    set y, 31
    mov y, y + y
    mov x, x + y                  ; K + 4 - e
idle_pad:
    jmp x--, idle_pad             ; K + 5 - e ticks: the wait starts at T + 74
    wait 1 pin 0 timeout          ; trap: 600 low samples reached
    set x, 2
    mov isr, ~x
    push                          ; 0xFFFD: idle after the frame < 600: the frame
    jmp errskip                   ; just reported is retracted (error)
err:                              ; any error inside a frame
    set x, 1
    mov isr, ~x
    push                          ; trailer 0xFFFE: bad frame
errskip:                          ; skip to the next low run of >= 600
    wait 0 pin 0 [31]
    nop [31]
    nop [9]
    wait 1 pin 0 timeout
    jmp errskip
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
; ---------------- page 1 ----------------
    jmp errS1
    jmp errS1
    jmp errS1
    jmp errS1
    jmp errS1
    jmp errS1
    jmp errS1
    jmp errS1
    jmp errS1
    jmp errS1
    jmp errS1
    jmp errS1
    jmp errS1
    jmp errS1
    jmp errS1
    jmp errS1
    jmp errS1
    jmp errS1
    jmp errS1
    jmp errS1
    jmp errS1
    jmp errS1
    jmp errS1
    jmp ok1
    jmp ok1
    jmp ok1
    jmp f1
    jmp errS1
    jmp errS1
    jmp errS1
    jmp errS1
    jmp errS1
W1:
    wait any edge 0
    mov x, y
    mov x, x + time
    mov osr, x
    mov y, ~time
    out x, 8
    jmp x--, errS1
    out pc, 5
ok1:
    mov crc, null                 ; new frame: CRC-8 (poly 0x2F00 left-justified) = 0
    mov isr, null
    set x, 1
    mput mac.bias, x              ; ACC = 0
    set x, 2
    mput mac.macc, x              ; ACC = -2 (the closing flag's two runs are counted)
    ljmp W2
f1:
    out x, 1
    jmp !x, f1_a
    jmp errS1
f1_a:
    out x, 1
    jmp !x, ok1
    out x, 1
    jmp !x, ok1
    jmp errS1
errS1:
    ljmp err
    jmp errS1
    jmp errS1
    jmp errS1
    jmp errS1
    jmp errS1
    jmp errS1
; ---------------- page 2 ----------------
    jmp errS2
    jmp errS2
    jmp errS2
    jmp errS2
    jmp errS2
    jmp errS2
    jmp errS2
    jmp errS2
    jmp errS2
    jmp errS2
    jmp errS2
    jmp errS2
    jmp errS2
    jmp errS2
    jmp errS2
    jmp errS2
    jmp errS2
    jmp errS2
    jmp errS2
    jmp errS2
    jmp errS2
    jmp errS2
    jmp errS2
    jmp ok2
    jmp ok2
    jmp ok2
    jmp f2
    jmp errS2
    jmp errS2
    jmp errS2
    jmp errS2
    jmp errS2
W2:
    wait any edge 0
    mov x, y
    mov x, x + time
    mov osr, x
    mov y, ~time
    out x, 8
    jmp x--, errS2
    out pc, 5
ok2:
    ljmp W3
f2:
    out x, 1
    jmp !x, f2_a
    jmp errS2
f2_a:
    out x, 1
    jmp !x, ok2
    out x, 1
    jmp !x, ok2
    jmp errS2
errS2:
    ljmp err
    jmp errS2
    jmp errS2
    jmp errS2
    jmp errS2
    jmp errS2
    jmp errS2
    jmp errS2
    jmp errS2
    jmp errS2
    jmp errS2
    jmp errS2
    jmp errS2
; ---------------- page 3 ----------------
    jmp errS3
    jmp errS3
    jmp errS3
    jmp errS3
    jmp errS3
    jmp c1
    jmp s3f1
    jmp errS3
    jmp errS3
    jmp errS3
    jmp errS3
    jmp c2
    jmp c2
    jmp s3f2
    jmp errS3
    jmp errS3
    jmp errS3
    jmp c3
    jmp c3
    jmp s3f3
    jmp errS3
    jmp errS3
    jmp errS3
    jmp c4
    jmp c4
    jmp c4
    jmp s3f4
    jmp errS3
    jmp errS3
    jmp errS3
    jmp errS3
    jmp errS3
c1:                               ; symbol 0
    in null, 1
    in null, 1
W3:
    wait any edge 0
    mov x, y
    mov x, x + time
    mov osr, x
    mov y, ~time
    out x, 8
    jmp x--, errS3
    mput mac.macc, x
    out pc, 5
c2:                               ; symbol 1
    in null, 1
    set x, 1
    in x, 1
    jmp W3
c3:                               ; symbol 2
    set x, 1
    in x, 1
    in null, 1
    jmp W3
c4:                               ; 4U: symbol 3 or closing flag
    ljmp W4
s3f1:
    ljmp b_f1
s3f2:
    ljmp b_f2
s3f3:
    ljmp b_f3
s3f4:
    ljmp b_f4
errS3:
    ljmp err
    jmp errS3
; ---------------- page 4 ----------------
    jmp errS4
    jmp errS4
    jmp errS4
    jmp errS4
    jmp errS4
    jmp sym3
    jmp s4f1
    jmp errS4
    jmp errS4
    jmp errS4
    jmp errS4
    jmp errS4
    jmp errS4
    jmp errS4
    jmp errS4
    jmp errS4
    jmp errS4
    jmp errS4
    jmp errS4
    jmp errS4
    jmp errS4
    jmp errS4
    jmp errS4
    jmp close
    jmp close
    jmp close
    jmp s4f4
    jmp errS4
    jmp errS4
    jmp errS4
    jmp errS4
    jmp errS4
W4:
    wait any edge 0
    mov x, y
    mov x, x + time
    mov osr, x
    mov y, ~time
    out x, 8
    jmp x--, errS4
    mput mac.macc, x
    out pc, 5
sym3:                             ; 4U + 1U stuff: symbol 3
    set x, 1
    in x, 1
    in x, 1
    mput mac.macc, x              ; ACC -= 1: two runs, one symbol
    ljmp W3
close:                            ; 4U 4U: closing flag
    jmp pin, totail               ; line high now: the second run was low
    ljmp idlechk
totail:
    ljmp W5
s4f1:
    ljmp a_f1
s4f4:
    ljmp a_f4
errS4:
    ljmp err
    jmp errS4
    jmp errS4
    jmp errS4
    jmp errS4
    jmp errS4
    jmp errS4
; ---------------- page 5 ----------------
    jmp errS5
    jmp errS5
    jmp errS5
    jmp errS5
    jmp errS5
    jmp okT
    jmp f5
    jmp errS5
    jmp errS5
    jmp errS5
    jmp errS5
    jmp errS5
    jmp errS5
    jmp errS5
    jmp errS5
    jmp errS5
    jmp errS5
    jmp errS5
    jmp errS5
    jmp errS5
    jmp errS5
    jmp errS5
    jmp errS5
    jmp errS5
    jmp errS5
    jmp errS5
    jmp errS5
    jmp errS5
    jmp errS5
    jmp errS5
    jmp errS5
    jmp errS5
W5:
    wait any edge 0
    mov x, y
    mov x, x + time
    mov osr, x
    mov y, ~time
    out x, 8
    jmp x--, errS5
    out pc, 5
okT:
    ljmp idlechk
f5:
    out x, 1
    jmp !x, okT
    out x, 1
    jmp !x, okT
    out x, 1
    jmp !x, okT
    jmp errS5
errS5:
    ljmp err
    jmp errS5
    jmp errS5
    jmp errS5
    jmp errS5
    jmp errS5
    jmp errS5
    jmp errS5
    jmp errS5
    jmp errS5
    jmp errS5
    jmp errS5
    jmp errS5
    jmp errS5
; ---------------- page 6 ----------------
b_f1:
    out x, 1
    jmp !x, okc1
    out x, 1
    jmp !x, okc1
    out x, 1
    jmp !x, okc1
    jmp errS6
b_f2:
    out x, 1
    jmp !x, b_f2_a
    jmp errS6
b_f2_a:
    out x, 1
    jmp !x, okc2
    out x, 1
    jmp !x, okc2
    jmp errS6
b_f3:
    out x, 1
    jmp !x, okc3
    out x, 1
    jmp !x, okc3
    out x, 1
    jmp !x, okc3
    jmp errS6
b_f4:
    out x, 1
    jmp !x, b_f4_a
    jmp errS6
b_f4_a:
    out x, 1
    jmp !x, okc4
    out x, 1
    jmp !x, okc4
    jmp errS6
okc1:
    ljmp c1
okc2:
    ljmp c2
okc3:
    ljmp c3
okc4:
    ljmp W4
errS6:
    ljmp err
    jmp errS6
    jmp errS6
    jmp errS6
    jmp errS6
    jmp errS6
    jmp errS6
    jmp errS6
    jmp errS6
    jmp errS6
    jmp errS6
    jmp errS6
    jmp errS6
    jmp errS6
    jmp errS6
    jmp errS6
    jmp errS6
    jmp errS6
    jmp errS6
    jmp errS6
    jmp errS6
    jmp errS6
    jmp errS6
    jmp errS6
    jmp errS6
; ---------------- page 7 ----------------
a_f1:
    out x, 1
    jmp !x, oks3
    out x, 1
    jmp !x, oks3
    out x, 1
    jmp !x, oks3
    jmp errS7
a_f4:
    out x, 1
    jmp !x, a_f4_a
    jmp errS7
a_f4_a:
    out x, 1
    jmp !x, okcl
    out x, 1
    jmp !x, okcl
    jmp errS7
oks3:
    ljmp sym3
okcl:
    ljmp close
errS7:
    ljmp err
    jmp errS7
    jmp errS7
    jmp errS7
    jmp errS7
    jmp errS7
    jmp errS7
    jmp errS7
    jmp errS7
    jmp errS7
    jmp errS7
    jmp errS7
    jmp errS7
    jmp errS7
    jmp errS7
    jmp errS7
    jmp errS7
    jmp errS7
    jmp errS7
    jmp errS7
    jmp errS7
    jmp errS7
    jmp errS7
    jmp errS7
    jmp errS7
    jmp errS7
    jmp errS7
    jmp errS7
    jmp errS7
    jmp errS7
    jmp errS7
    jmp errS7
    jmp errS7
    jmp errS7
    jmp errS7
    jmp errS7
    jmp errS7
    jmp errS7
    jmp errS7
    jmp errS7
    jmp errS7
    jmp errS7
    jmp errS7
    jmp errS7
