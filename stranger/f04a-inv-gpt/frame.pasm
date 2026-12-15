; Engine 1. WAIT clears the strobe, engine 0 clears the class bits.
; Flag 6 means loss of sync, 7 is sticky invalid-capture status.
.program frame
.trap bad
open:
    wait 0 flag 5               ; unbounded idle until the first rise
    wait 1 flag 4 timeout       ; watchdog for high without a falling edge
    skip flag 3
    jmp bad
    wait 1 flag 4 timeout
    skip flag 3
    jmp bad
    mov crc, null
    mov isr, null
    set x, 17                   ; remaining byte capacity including check
    set y, 7                    ; 7,5,3,1 at symbol entry: low bit always 1
symbol:
    wait 1 flag 4 timeout
    skip !flag 6
    jmp bad
    skip !flag 3
    jmp lookahead
    skip !flag 0
    jmp pair00
    skip !flag 1
    jmp pair01
    skip !flag 2
    jmp pair10
    jmp bad
lookahead:
    wait 1 flag 4 timeout
    skip !flag 3
    jmp close
    skip flag 0
    jmp bad
    in y, 1                     ; long with short stuff -> 11
    in y, 1
    jmp count
pair10:
    in y, 1
    in null, 1
    jmp count
pair01:
    in null, 1
    in y, 1
    jmp count
pair00:
    in null, 1
    in null, 1
count:
    jmp y--, second
second:
    jmp y--, symbol
    jmp !x, bad
    ; ISR holds [previous byte | new byte]. Only publish previous.
    mov osr, isr
    out isr, 8
    set y, 17
    skip x==y
    push
    out isr, 8
    set y, 7
    jmp x--, symbol

bad:
    set flag, 7
resync:
    skip !flag 5                ; did the failed test itself see idle?
    jmp reset
    wait 1 flag 4
    jmp resync
reset:
    clr flag, 6
    jmp open

close:
    ; We are already in the run after the closing flag.
    jmp pin, tail
    jmp check
tail:
    wait 1 flag 4 timeout
    skip flag 0
    jmp bad
check:
    mov osr, x
    set x, 7
    jmp x!=y, reject            ; partial byte
    mov x, osr
    set y, 16
    skip x<y                    ; 2..17 complete bytes
    jmp reject
    mov x, crc                  ; zero residue including check byte
    jmp !x, gap
reject:
    ljmp bad
gap:
    wait 1 flag 4 timeout
    skip flag 5
    jmp reject
    skip !flag 6
    jmp reject
    mov isr, ~null              ; frame terminator in packet RAM
    push
    ljmp open
