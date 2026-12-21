; Engine 0: WEAVE-8 line receiver.  CLKDIV 0 (1 tick = 20 ns).
; JMP_PIN = 8 (CLK), IN_BASE = 9 (DAT), IN shifts left, no autopush.
; Per frame it pushes: the 8 header bits (one word), then every 16 data
; bits (one word each), then, 150 clocks after the last edge, a trailer:
;   [15:4] = -(words pushed in this frame), [3:0] = bits still missing
;   from the current word, minus 1 (15 = none pending).
; Y = bits left in the word, OSR = minus the word count, X = timer.
; t = clocks since the poll that saw the edge.
.program weave_rx
.wrap_target
    mov osr, null
    set y, 7                ; header: 8 bits
    wait 1 gpio 8           ; t=0, CLK idles 0: first edge is a rise
edge:
    in pins, 1              ; t=1: the bit
    jmp !y, word            ; t=2
    jmp y--, cont [4]       ; t=3..7 (always taken)
word:
    push                    ; t=3
    set y, 15
    mov x, osr              ; word count -= 1
    jmp x--, dec
dec:
    mov osr, x              ; t=7
cont:
    jmp pin, high           ; t=8: which level are we in?
    set x, 12 [26]          ; t=10..36 (a fall comes 1 later, by hw's jmp)
    jmp pin, err            ; t=37: spacing <= 37
lw: jmp pin, edge           ; t=38, 40 .. 62
    jmp x--, lw
    set x, 28               ; t=64
l2: jmp pin, err            ; t=65, 68 .. 149: spacing 63..149
    jmp x--, l2 [1]
    mov isr, osr            ; gap: end of frame
    in y, 4
    push
.wrap
high:
    set x, 12 [27]          ; t=9..36
    jmp pin, hw             ; t=37
    jmp err
hw: jmp pin, h2             ; t=38, 40 .. 62
    jmp edge
h2: jmp x--, hw             ; CLK may not rest high: falls into err
err:
    set flag, 0             ; timing error: say so and stop
    jmp err
