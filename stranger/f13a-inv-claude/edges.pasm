; QUINTRUN receiver, engine 0: run timer and run classifier.
; Config: CLKDIV 0, ORIGIN 0, IN_BASE 8 and JMP_PIN 8 (pin 8 = ui_in[0] =
; LINE), IN left, OUT_RIGHT, autopush at 16, TIMEOUT 300, TRAP = longrun.
;
; Every run of LINE is classified with the spec's windows, exactly:
;   symbol s  26+30s <= n <= 54+30s     START  220 <= n <= 280, low
;   LONG      n >= 300                  BADRUN anything else
; Symbols are packed three to a word: 1111111 s1 s2 s3 (s1 in bits 8:6);
; frames have 6(N+1) symbols, so a START is always followed by whole
; words. Events are single words (bit 13 clear, unlike data words):
;   0x8000 START    0xC000 LONG    0x9000 BADRUN (also a 220..280 high run)
; An event discards a part-filled word. DMA channel 0 moves every word into
; the packet-RAM ring 0..127 for engine 1 (decode.pasm).
;
; Timing: CRC V holds ~(TIME of the previous edge, 2 ticks after its
; detection), so X = TIME + CRC = n - 3. The run is classified by a jump
; table on b = (n - 3) >> 4 (2-word entries in page 1) and, in the buckets
; that hold a window edge, by Y = (n - 3) & 15. The longest path from an
; edge to the next wait is 24 ticks, and every run is at least 30 samples.
; A wait that stalls 300 times (a run of more than about 310 samples) traps
; to longrun: LONG is reported at once and the edge is then only timed.

; ================================================================ page 0
    mov isr, null
    mov x, ~null
    in x, 7                 ; ISR: the seven marker ones of the first word
    mov crc, null
.wrap_target
loop:
    wait any edge 0 timeout
    mov x, time
    mov x, x + crc          ; n - 3
    mov crc, ~time          ; for the next run
    mov osr, x
    out y, 4                ; Y = (n - 3) & 15
    mov x, osr
    mov x, x + x            ; 2 b
    page 1
    mov pc, x               ; -> table entry b
K0: set x, 0
    jmp sym
K1: set x, 1
    jmp sym
K2: set x, 2
    jmp sym
K3: set x, 3
    jmp sym
K4: set x, 4
sym:
    in x, 3                 ; the third symbol of a word autopushes it
    mov x, isr
    jmp !x, pre             ; pushed: start the next word
.wrap
pre:
    mov x, ~null
    in x, 7
    jmp loop
; edge buckets (Y = (n - 3) & 15, n = 16 b + 3 + Y)
R1: set x, 6                ; n 19..25 BADRUN, 26..34 symbol 0
    skip x<y
    jmp KBt
    jmp K0
R3: set x, 4                ; n 51..54 symbol 0, 55 BADRUN, 56..66 symbol 1
    skip x<y
    jmp R3b
    jmp K1
R3b:
    jmp x!=y, K0
    jmp KBt
R5: set x, 2                ; n 83..84 symbol 1, 85 BADRUN, 86..98 symbol 2
    skip x<y
    jmp R5b
    jmp K2
R5b:
    jmp x!=y, K1
    jmp KBt
R7: jmp !y, KBt             ; n 115 BADRUN, 116..130 symbol 3
    jmp K3
R8: set x, 14               ; n 131..144 symbol 3, 145 BADRUN, 146 symbol 4
    skip x<y
    jmp R8b
    jmp K4
R8b:
    jmp x!=y, K3
    jmp KBt
R10:
    set x, 11               ; n 163..174 symbol 4, 175..178 BADRUN
    skip x<y
    jmp K4
KBt:
    ljmp KB

    nop
    nop
    nop
    nop
    nop
    nop
; ================================================================ page 1
; entry b = (n - 3) >> 4, two words each (n < 515; longer runs trap)
    ljmp KB                 ; b= 0: n 3..18
    ljmp R1                 ; b= 1: n 19..34
    ljmp K0                 ; b= 2: n 35..50
    ljmp R3                 ; b= 3: n 51..66
    ljmp K1                 ; b= 4: n 67..82
    ljmp R5                 ; b= 5: n 83..98
    ljmp K2                 ; b= 6: n 99..114
    ljmp R7                 ; b= 7: n 115..130
    ljmp R8                 ; b= 8: n 131..146
    ljmp K4                 ; b= 9: n 147..162
    ljmp R10                ; b=10: n 163..178
    ljmp KB                 ; b=11: n 179..194
    ljmp KB                 ; b=12: n 195..210
    ljmp R13                ; b=13: n 211..226
    ljmp KS                 ; b=14: n 227..242
    ljmp KS                 ; b=15: n 243..258
    ljmp KS                 ; b=16: n 259..274
    ljmp R17                ; b=17: n 275..290
    ljmp R18                ; b=18: n 291..306
    ljmp KL                 ; b=19: n 307..322
    ljmp KL                 ; b=20: n 323..338
    ljmp KL                 ; b=21: n 339..354
    ljmp KL                 ; b=22: n 355..370
    ljmp KL                 ; b=23: n 371..386
    ljmp KL                 ; b=24: n 387..402
    ljmp KL                 ; b=25: n 403..418
    ljmp KL                 ; b=26: n 419..434
    ljmp KL                 ; b=27: n 435..450
    ljmp KL                 ; b=28: n 451..466
    ljmp KL                 ; b=29: n 467..482
    ljmp KL                 ; b=30: n 483..498
    ljmp KL                 ; b=31: n 499..514

; ================================================================ page 2
R13:
    set x, 8                ; n 211..219 BADRUN, 220..226 START
    skip x<y
    jmp KB
    jmp KS
R17:
    set x, 5                ; n 275..280 START, 281..290 BADRUN
    skip x<y
    jmp KS
    jmp KB
R18:
    set x, 8                ; n 291..299 BADRUN, 300..306 LONG
    skip x<y
    jmp KB
    jmp KL
KS: jmp pin, KS1            ; LINE high now: the run was low
    jmp KB
KS1:
    set x, 1
    mov isr, ::x            ; 0x8000 START
    push
    ljmp pre
KB: set x, 9
    mov isr, ::x            ; 0x9000 BADRUN
    push
    ljmp pre
KL: set x, 3
    mov isr, ::x            ; 0xC000 LONG
    push
    ljmp pre
.trap longrun
longrun:                    ; the wait timed out: a run of more than ~310 samples
    set x, 3
    mov isr, ::x            ; 0xC000 LONG
    push
    wait 0 pin 0            ; the end of the (high) run: time it only. A level
    nop                     ; wait, so an edge during the 3 ticks above is not
    nop                     ; lost (the next run then reads at most 3 short)
    mov crc, ~time          ; same tick after the wait as in loop
    mov x, ~null
    in x, 7
    ljmp loop
