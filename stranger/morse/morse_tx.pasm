.program morse_tx
; Morse code transmitter (ITU-R M.1677-1 timing), one character per TX FIFO
; word. The firmware holds the code table: the host sends a character's
; table index, never its dits and dahs.
;
; Timing: one unit = 32 ticks. Dit = 1 unit high, dah = 3, gap inside a
; letter = 1 unit low, between letters 3, between words 7. Every path is
; counted to the tick (see the comments); the host picks CLKDIV.
;
; FIFO word (out_right, LSB first):
;   bit 0     1 = a word ends after this character (7-unit gap, not 3)
;   bit 1     table page: 0 = page 1, 1 = page 2
;   bits 2-7  offset of the character's entry in that page (labels ch_*)
; Table entry: X = A, then a handler makes X = 2A + b = v, where
;   v = (1 << length) | pattern, pattern bit i = element i (1 = dah),
; first element in bit 0; the leading 1 is a sentinel (sending stops when
; the remaining OSR value is 1).
; Config: set_base = the line, set_count = 1, out_right. The line idles low.
; Registers: ISR holds the word-end flag, OSR the pattern, X/Y scratch.
;
; Ticks from the pull to the first rising edge: pull 1, out 1, out 1,
; jmp 1, page 1, out pc 1, table 2, handler 3 + ljmp 2, mov osr 1 = 14.

.wrap_target
main:
    pull                     ; next character (stalls, line low, when idle)
    out isr, 1               ; ISR = word-end flag
    out x, 1                 ; page select
    jmp !x, sel1
    page 2
    out pc, 6                ; -> page 2 entry
sel1:
    page 1
    out pc, 6                ; -> page 1 entry
send:                        ; X = v (from a handler, via ljmp)
    mov osr, x
elem:
    set pins, 1      [29]    ; mark starts: 30 ticks
    out y, 1                 ; 1 tick: element (1 = dah)
    jmp !y, dit              ; 1 tick: dit mark = 32 ticks = 1 unit
    nop              [31]    ; dah: 2 more units
    nop              [31]
dit:
    set pins, 0      [28]    ; space starts: 29 ticks
    mov x, osr               ; remaining pattern with sentinel
    set y, 1
    jmp x!=y, elem           ; 32 ticks low = 1 unit, next element
    mov x, isr       [31]    ; letter done: 32 more ticks
    jmp !x, main     [17]    ; 18 ticks; + 14 to the next mark = 96 = 3 units
    nop              [31]    ; word gap: 4 more units = 128 ticks
    nop              [31]
    nop              [31]
    nop              [31]
.wrap
    nop                      ; padding (never reached)
    nop                      ; padding (never reached)
    nop                      ; padding (never reached)
    nop                      ; padding (never reached)
    nop                      ; padding (never reached)
    nop                      ; padding (never reached)
    nop                      ; padding (never reached)
    nop                      ; padding (never reached)
    nop                      ; padding (never reached)
    nop                      ; padding (never reached)
    nop                      ; padding (never reached)
    nop                      ; padding (never reached)
    nop                      ; padding (never reached)
    nop                      ; padding (never reached)
    nop                      ; padding (never reached)
    nop                      ; padding (never reached)
    nop                      ; padding (never reached)
    nop                      ; padding (never reached)
    nop                      ; padding (never reached)
    nop                      ; padding (never reached)
    nop                      ; padding (never reached)
    nop                      ; padding (never reached)
    nop                      ; padding (never reached)
    nop                      ; padding (never reached)
    nop                      ; padding (never reached)
    nop                      ; padding (never reached)
    nop                      ; padding (never reached)
    nop                      ; padding (never reached)
    nop                      ; padding (never reached)
    nop                      ; padding (never reached)
    nop                      ; padding (never reached)
    nop                      ; padding (never reached)
    nop                      ; padding (never reached)
    nop                      ; padding (never reached)
    nop                      ; padding (never reached)
    nop                      ; padding (never reached)
    nop                      ; padding (never reached)
    nop                      ; padding (never reached)
    nop                      ; padding (never reached)
    nop                      ; padding (never reached)
; ---- page 1: table entries (2 words each), then the two handlers ----
ch_a:
    set x, 3             ; 'a' .-     v=6
    jmp h1_0
ch_b:
    set x, 8             ; 'b' -...   v=17
    jmp h1_1
ch_c:
    set x, 10            ; 'c' -.-.   v=21
    jmp h1_1
ch_d:
    set x, 4             ; 'd' -..    v=9
    jmp h1_1
ch_e:
    set x, 1             ; 'e' .      v=2
    jmp h1_0
ch_f:
    set x, 10            ; 'f' ..-.   v=20
    jmp h1_0
ch_g:
    set x, 5             ; 'g' --.    v=11
    jmp h1_1
ch_h:
    set x, 8             ; 'h' ....   v=16
    jmp h1_0
ch_i:
    set x, 2             ; 'i' ..     v=4
    jmp h1_0
ch_j:
    set x, 15            ; 'j' .---   v=30
    jmp h1_0
ch_k:
    set x, 6             ; 'k' -.-    v=13
    jmp h1_1
ch_l:
    set x, 9             ; 'l' .-..   v=18
    jmp h1_0
ch_m:
    set x, 3             ; 'm' --     v=7
    jmp h1_1
ch_n:
    set x, 2             ; 'n' -.     v=5
    jmp h1_1
ch_o:
    set x, 7             ; 'o' ---    v=15
    jmp h1_1
ch_p:
    set x, 11            ; 'p' .--.   v=22
    jmp h1_0
ch_q:
    set x, 13            ; 'q' --.-   v=27
    jmp h1_1
ch_r:
    set x, 5             ; 'r' .-.    v=10
    jmp h1_0
ch_s:
    set x, 4             ; 's' ...    v=8
    jmp h1_0
ch_t:
    set x, 1             ; 't' -      v=3
    jmp h1_1
h1_0:                       ; X = 2A
    mov x, x + x     [2]
    ljmp send
h1_1:                       ; X = 2A + 1
    set y, 1
    mov y, y + x
    mov x, x + y
    ljmp send
    nop                      ; padding (never reached)
    nop                      ; padding (never reached)
    nop                      ; padding (never reached)
    nop                      ; padding (never reached)
    nop                      ; padding (never reached)
    nop                      ; padding (never reached)
    nop                      ; padding (never reached)
    nop                      ; padding (never reached)
    nop                      ; padding (never reached)
    nop                      ; padding (never reached)
    nop                      ; padding (never reached)
    nop                      ; padding (never reached)
    nop                      ; padding (never reached)
    nop                      ; padding (never reached)
    nop                      ; padding (never reached)
    nop                      ; padding (never reached)
; ---- page 2: table entries (2 words each), then the two handlers ----
ch_u:
    set x, 6             ; 'u' ..-    v=12
    jmp h2_0
ch_v:
    set x, 12            ; 'v' ...-   v=24
    jmp h2_0
ch_w:
    set x, 7             ; 'w' .--    v=14
    jmp h2_0
ch_x:
    set x, 12            ; 'x' -..-   v=25
    jmp h2_1
ch_y:
    set x, 14            ; 'y' -.--   v=29
    jmp h2_1
ch_z:
    set x, 9             ; 'z' --..   v=19
    jmp h2_1
ch_1:
    set x, 31            ; '1' .----  v=62
    jmp h2_0
ch_2:
    set x, 30            ; '2' ..---  v=60
    jmp h2_0
ch_3:
    set x, 28            ; '3' ...--  v=56
    jmp h2_0
ch_4:
    set x, 24            ; '4' ....-  v=48
    jmp h2_0
ch_5:
    set x, 16            ; '5' .....  v=32
    jmp h2_0
ch_6:
    set x, 16            ; '6' -....  v=33
    jmp h2_1
ch_7:
    set x, 17            ; '7' --...  v=35
    jmp h2_1
ch_8:
    set x, 19            ; '8' ---..  v=39
    jmp h2_1
ch_9:
    set x, 23            ; '9' ----.  v=47
    jmp h2_1
ch_0:
    set x, 31            ; '0' -----  v=63
    jmp h2_1
ch_slash:
    set x, 20            ; '/' -..-.  v=41
    jmp h2_1
ch_lparen:
    set x, 22            ; '(' -.--.  v=45
    jmp h2_1
ch_equals:
    set x, 24            ; '=' -...-  v=49
    jmp h2_1
ch_plus:
    set x, 21            ; '+' .-.-.  v=42
    jmp h2_0
h2_0:                       ; X = 2A
    mov x, x + x     [2]
    ljmp send
h2_1:                       ; X = 2A + 1
    set y, 1
    mov y, y + x
    mov x, x + y
    ljmp send
