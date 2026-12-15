; HEXPAIR interval-window checker, engine 1 (CLKDIV 0, IN_BASE 8, JMP_PIN 8).
; Measures every rise-to-rise interval m inside a message (engine 0's flag 0)
; and checks |m - 100k| <= 4k + 6 for some k in 1..11 (TASK.md receiver rule);
; m > 1150 is left to engine 0 (it rejects it). On a violation: flag 3, halt.
; The host pushes three constants before the start: 1149, 8, 0xFFA0 (-96).
; R = tick the rise wait completes. The tail (jmp pin) runs at R+60 (R+59 on
; the long path): any tick in R+48..R+89 is right there.
.program hexpair_win
boot:   pull block              ; 1149
        mov crc, osr
        mov crc, crc swap       ; H = 1149
        pull block              ; 8
        mov isr, osr            ; ISR = 8 (count 0; never pushed)
        pull block              ; OSR = 0xFFA0 = -96
        jmp rise
lead:   nop [1]                 ; R+3, R+4
        mov crc, time           ; R+5  V = now
        nop [31]                ; R+6..37
        nop [20]                ; R+38..58
        jmp t59                 ; R+59
long:   nop [31]                ; R+11..42
        nop [14]                ; R+43..57
        jmp t59                 ; R+58
t59:    jmp pin, bad            ; R+60 (R+59 long) pulse over, next rise not before 90
        jmp rise
bad:    set flag, 3
halt:   jmp halt
rise:   wait 1 pin 0            ; R
        skip flag 0             ; R+1  message open (before engine 0's LEAD set)
        jmp lead                ; R+2
        mov x, ~crc             ; R+3  ~prev
        mov x, x + time         ; R+4  X = m - 2 (prev stored at R+5)
        mov crc, time           ; R+5  V = now
        mov crc, crc swap       ; R+6
        mov y, crc              ; R+7  Y = 1149
        mov crc, crc swap       ; R+8
        skip x<y                ; R+9  m <= 1150: check it
        jmp long                ; R+10
        mov x, x + osr          ; R+11
        mov x, x + isr          ; R+12 X = u = m - 90
        set y, 21               ; R+13 B = 2(4k+6)+1, k = 1
        clr flag, 4             ; R+14
        ; k = 1..11: in window <=> u < B; then u -= 96, B += 8   (R+15..R+57)
        skip x>=y
        set flag, 4
        mov x, x + osr
        mov y, y + isr
        skip x>=y
        set flag, 4
        mov x, x + osr
        mov y, y + isr
        skip x>=y
        set flag, 4
        mov x, x + osr
        mov y, y + isr
        skip x>=y
        set flag, 4
        mov x, x + osr
        mov y, y + isr
        skip x>=y
        set flag, 4
        mov x, x + osr
        mov y, y + isr
        skip x>=y
        set flag, 4
        mov x, x + osr
        mov y, y + isr
        skip x>=y
        set flag, 4
        mov x, x + osr
        mov y, y + isr
        skip x>=y
        set flag, 4
        mov x, x + osr
        mov y, y + isr
        skip x>=y
        set flag, 4
        mov x, x + osr
        mov y, y + isr
        skip x>=y
        set flag, 4
        mov x, x + osr
        mov y, y + isr
        skip x>=y
        set flag, 4
        mov x, x + osr
        skip flag 4             ; R+58 (page 1 from here)
        jmp bad1                ; R+59
        jmp pin, bad1           ; R+60 pulse over, next rise not before 90
        ljmp rise
bad1:   set flag, 3
halt1:  jmp halt1
