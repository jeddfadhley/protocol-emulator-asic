; QUARUN receiver, engine 0: run slicer, framer, and store for payload words 0-3.
; (runs_b.pasm, engine 2, is this program without the flag writes, storing words
;  4-7 instead. gen_b.py makes it.)
; Pin 8 = DATA (IN_BASE = JMP_PIN = 8). CLKDIV 0: 1 tick = 1 sample.
;
; T = the tick on which the wait for an edge completes: the end of the run that
; is measured (n samples) and the start of the next one. "T+k" is the tick of
; that instruction. OSR always holds ~time taken at T+3 of the last edge.
; ISR collects the symbols, MSB first; a full word is pushed when the next
; symbol, or the frame's end, arrives.
;
; Flags to engine 1: 2 = strobe. 3 = 0: a symbol, value in flags 1:0.
;   3 = 1: an event, flags 1:0 = 01 frame closed, 00 error,
;   10 the idle after a closed frame was shorter than 600 samples.
; Flag 7 (from engine 1): the message has passed its 33rd symbol.
.program runs_a
    ljmp start
; ==== page 0: a body run
body:
    wait any edge 0         ; T
    mov x, osr
    mov x, x + time
    mov osr, ~time          ; T+3
    mov x, ~x               ;       x = 1 - n
    set y, 28
    mov x, x + y
    mov x, x + y            ; T+7   x = 57 - n
    set y, 15
    skip x>=y
    jmp s0                  ; T+10  n = 43..57
    set y, 26
    mov x, x + y
    mov x, x + y            ;       x = 109 - n
    set y, 19
    skip x>=y
    jmp s1                  ; T+16  n = 91..109
    set y, 26
    mov x, x + y
    mov x, x + y            ;       x = 161 - n
    set y, 23
    skip x>=y
    jmp s2                  ; T+22  n = 139..161
    set y, 26
    mov x, x + y
    mov x, x + y            ;       x = 213 - n
    set y, 27
    skip x<y
    jmp err_b               ; T+28  not 187..213: no class
    ljmp after4             ; T+29
s0: set y, 0 [12]           ; T+11
    clr flag, 0             ; T+24
    clr flag, 1
    jmp sym                 ; T+26
s1: set y, 1 [6]            ; T+17
    set flag, 0             ; T+24
    clr flag, 1
    jmp sym
s2: clr flag, 0             ; T+23
    set flag, 1
    set y, 2 [1]
sym:
    skip flag 7             ; T+27  words 4-7 belong to engine 2
    push iffull noblock
    nop                     ;       (keeps step with engine 2)
    in y, 2
    set flag, 2             ; T+31  every symbol is strobed at T+31
    jmp body                ; T+32
err_b:
    ljmp err                ; T+29, T+30
    nop                     ; to the end of the page (never run)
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
; ==== page 1: the run after a 4U run: 1U = symbol 3, 4U = closing flag
after4:
    wait any edge 0         ; T
    mov x, osr
    mov x, x + time
    mov osr, ~time          ; T+3
    mov x, ~x
    set y, 28
    mov x, x + y
    mov x, x + y            ; T+7   x = 57 - n
    set y, 15
    skip x<y
    jmp not_1u              ; T+10
    set y, 3 [11]           ; T+11
    set flag, 0             ; T+23
    set flag, 1
    ljmp sym                ; T+25, T+26
not_1u:
    set y, 26               ; T+11
    mov y, y + y
    mov x, x + y
    mov x, x + y
    mov x, x + y            ; T+15  x = 213 - n
    set y, 27
    skip x<y
    jmp err_4               ; T+18
    jmp pin, tail           ; T+19  second closing run was low: a tail follows
    jmp closed              ; T+20
tail:
    wait any edge 0         ; T
    mov x, osr
    mov x, x + time
    mov osr, ~time
    mov x, ~x
    set y, 28
    mov x, x + y
    mov x, x + y
    set y, 15
    skip x<y
    jmp err_t [10]          ; T+10..T+20 (cancelled or not)
closed:                     ; T+21, the line is low
    skip flag 7
    push iffull noblock
    mov isr, null
    set flag, 0
    clr flag, 1
    set flag, 3
    set flag, 2             ; T+27  frame closed
    ljmp gap                ; T+28, T+29
err_4:
    ljmp err [10]           ; T+19..T+30
err_t:
    ljmp err [8]            ; T+21..T+30
    nop                     ; to the end of the page (never run)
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
; ==== page 2: the idle after a frame, the first flag run
gap:                        ; the line must still be low at T+599
    set x, 17               ; T+30
    mov x, x + x
    mov x, x + x
    mov x, x + x
    mov x, x + x            ;       272
    set y, 8
    mov x, x + y            ; T+36  280
gap_l:
    jmp pin, short_gap      ; T+37, T+39 .. T+597
    jmp x--, gap_l
    jmp pin, short_gap      ; T+599
idle:
    wait 1 pin 0 [2]        ; T (at the earliest 600 after the last edge)
    mov osr, ~time          ; T+3
o1: wait any edge 0         ; T: end of the first flag run
    mov x, osr
    mov x, x + time
    mov osr, ~time          ; T+3
    mov x, ~x               ;       x = 1 - n
    set y, 26
    mov y, y + y
    mov y, y + y
    mov x, x + y
    mov x, x + y
    set y, 4
    mov x, x + y            ; T+11  x = 213 - n
    set y, 27
    skip x<y
    jmp err_o               ; T+14
    ljmp o2
err_o:
    ljmp err [14]           ; T+15..T+30
short_gap:
    clr flag, 0
    set flag, 1
    set flag, 3
    set flag, 2             ; the idle was too short
    ljmp resync
start:                      ; a capture must start low, for any time
    jmp pin, start_hi
    jmp idle
start_hi:
    ljmp err                ; X = 0 here, so err goes on to resync
    nop                     ; to the end of the page (never run)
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
; ==== page 3: the second flag run, errors
o2: wait any edge 0         ; T
    mov x, osr
    mov x, x + time
    mov osr, ~time          ; T+3
    mov x, ~x
    set y, 26
    mov y, y + y
    mov y, y + y
    mov x, x + y
    mov x, x + y
    set y, 4
    mov x, x + y            ; T+11  x = 213 - n
    set y, 27
    skip x<y
    jmp err_o2              ; T+14
    ljmp body
err_o2:
    jmp err [15]            ; T+15..T+30
; An error, always reached at T+31. Report it, then find 600 low samples.
err:
    mov isr, null
    clr flag, 0
    clr flag, 1
    set flag, 3
    set flag, 2             ; T+35
    jmp pin, err_hi         ; T+36
low:                        ; T+37: low since T
    set x, 17
    mov x, x + x
    mov x, x + x
    mov x, x + x
    mov x, x + x
    set y, 4
    mov x, x + y [1]        ; T+43  276
low_l:
    jmp pin, resync         ; T+45, T+47 .. T+597
    jmp x--, low_l
    jmp pin, resync         ; T+599
    wait 1 pin 0 [2]        ; T+600 at the earliest, as at idle
    mov osr, ~time
    ljmp o1
resync:
    wait 0 pin 0 [31]       ; T
    jmp low [4]             ; T+32..T+36
; The bad run was low. If it had 600 samples or more it was itself an idle,
; and the run that began at T is a first flag run. x = 213 - n here:
; n < 600 when x + 386 (unsigned) < 600.
err_hi:
    set y, 24               ; T+37
    mov y, y + y
    mov y, y + y
    mov y, y + y
    mov y, y + y
    mov x, x + y            ;       + 384
    set y, 2
    mov x, x + y
    set y, 19
    mov y, y + y
    mov y, y + y
    mov y, y + y
    mov y, y + y
    mov y, y + y            ;       608
    skip x>=y
    jmp resync
    ljmp o1
