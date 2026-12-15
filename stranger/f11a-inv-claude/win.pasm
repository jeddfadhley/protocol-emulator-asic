; f11a run-window checker, engine 1, CLKDIV 0. Runs beside rx.pasm.
;
; Config (handin.py): IN_BASE = 8, autopush off.
;
; For every digit run and the end pulse it applies the spec's exact rule
; "n is k units when |64 n - 4 k S| <= S", k = 2..6, in the 32n domain:
;     64 n >= (4k-1) S  <=>  32 n >= L_k = ceil((4k-1) S / 2)
;     64 n <= (4k+1) S  <=>  32 n <= L_k + W,  W = floor(9S/2) - ceil(7S/2)
; with L_k = L_2 + 2S (k-2). So x = 32 n - L_2 must be >= 0, and x is in
; window k when x <= W; between windows it steps down by 2S and must stay
; >= 0. A run in the 6U window ends the message: flag 3 ("runs OK").
; A run outside every window: flag 4 ("bad run"), then halt.
; Engine 0 waits for either flag at the end pulse.
;
; While digits run: OSR = ~(time of last edge + 2), V (CRC) = -L_2,
; ISR = -2S, Y = W + 1 = S | 1.

.program f11a_win

top:
    wait 1 pin 0                ; edge 1, tick T
    nop                         ; T+1
    mov osr, ~time              ; T+2
    wait 0 pin 0                ; edge 2
    wait 1 pin 0                ; edge 3
    wait 0 pin 0                ; edge 4
    wait 1 pin 0                ; edge 5, tick T
    mov x, osr                  ; T+1
    mov osr, ~time              ; T+2
    mov x, x + time             ; T+3: x = S
    mov y, x                    ; y = S
    mov isr, ::x
    in null, 1
    mov x, ::isr                ; S >> 1
    mov x, x + x                ; S & ~1
    mov crc, x                  ; V = S & ~1 (for later)
    mov x, y
    mov x, x + x
    mov x, x + x
    mov x, x + x                ; 8S
    mov y, ~y                   ; -S-1
    mov x, x + y                ; 7S - 1
    mov isr, ::x
    in null, 1
    mov x, ::isr                ; (7S-1) >> 1 = L_2 - 1
    mov x, ~x                   ; -L_2
    mov crc, crc swap           ; H = S & ~1
    mov crc, x                  ; V = -L_2
    mov y, y + y                ; -2S - 2
    set x, 2
    mov y, y + x                ; -2S
    mov isr, y                  ; ISR = -2S
    mov crc, crc swap
    mov y, crc                  ; S & ~1
    mov crc, crc swap           ; V = -L_2 again
    set x, 1
    mov y, y + x                ; Y = S | 1 = W + 1
    ljmp run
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

; ---- page 1: one run per pass ----
run:
    wait any edge 0             ; tick T
    mov x, osr                  ; T+1
    mov osr, ~time              ; T+2
    mov x, x + time             ; T+3: n
    mov x, x + x
    mov x, x + x
    mov x, x + x
    mov x, x + x
    mov x, x + x                ; 32 n
    mov x, x + crc              ; 32 n - L_2
    skip !xneg
    jmp bad                     ; below the 2U window
    skip x>=y
    jmp run                     ; 2U
    mov x, x + isr
    skip !xneg
    jmp bad
    skip x>=y
    jmp run                     ; 3U
    mov x, x + isr
    skip !xneg
    jmp bad
    skip x>=y
    jmp run                     ; 4U
    mov x, x + isr
    skip !xneg
    jmp bad
    skip x>=y
    jmp run                     ; 5U
    mov x, x + isr
    skip !xneg
    jmp bad
    skip x<y
    jmp bad                     ; beyond the 6U window
    set flag, 3                 ; 6U: the end pulse, every run was good
    ljmp top
bad:
    set flag, 4
    jmp bad
