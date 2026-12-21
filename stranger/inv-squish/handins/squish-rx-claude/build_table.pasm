; squish-rx table builder (runs once, on engine 1, before the signal).
; Owns the MAC and writes the symbol table T1 into packet RAM words 0..177:
;   T1[a] = n   if a + 2 is 5n-1, 5n or 5n+1 with n in 8..16
;   T1[a] = 0   otherwise (timing error)
; a = d - 2, where d is a flip spacing in samples (rx.pasm measures d - 2).
; Word 1 doubles as rx.pasm's byte counter (zeroed here too).
; Config: CLKDIV 0, PULL_THRESH 9, ISR = 0 after restart (the zero source).
    set x, 0
    mput mac.pw, x
    set x, 31
za: mput mac.wr, isr        ; words 0..31 = 0
    jmp x--, za
    set x, 4
zb: mput mac.wr, isr        ; words 32..36 = 0  (d <= 38)
    jmp x--, zb
    set y, 8
    mov y, ~y               ; Y = ~n, n = 8
    mov osr, null           ; OSR count 0: counts the 9 values of n
lb: mov x, ~y               ; X = n
    mput mac.wr, x          ; d = 5n-1
    mput mac.wr, x          ; d = 5n
    mput mac.wr, x          ; d = 5n+1
    mput mac.wr, isr        ; d = 5n+2: error
    mput mac.wr, isr        ; d = 5n+3: error
    jmp y--, lb2            ; Y = ~(n+1)
lb2: out null, 1
    jmp !osre, lb           ; 9 passes: n = 8..16 (words 37..81)
    set x, 31
zc: mput mac.wr, isr        ; words 82..113 = 0
    jmp x--, zc
    set x, 31
zd: mput mac.wr, isr        ; words 114..145 = 0
    jmp x--, zd
    set x, 31
ze: mput mac.wr, isr        ; words 146..177 = 0
    jmp x--, ze
done:
    jmp done
