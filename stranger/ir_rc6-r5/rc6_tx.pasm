; Philips RC-6 mode 0 transmitter (envelope on pin 8 = uo_out[0], high = mark).
; Tick = CLKDIV 1388 + 1 = 1389 clocks at 50 MHz; 16 ticks = 1 t = 22224 clocks
; (nominal 22222.2, +0.008 %). Every half bit is 16 ticks, counted below.
; Config: SET_BASE = OUT_BASE = 8, SET_COUNT = OUT_COUNT = 1, OUT shifts left
; (MSB first), no autopull, PULL_THRESH 16.
; Host words per message: 1) toggle (0/1), 2) address << 8 | command.
.program rc6_tx
.wrap_target
    pull block              ; toggle -> OSR (line idles low while waiting)
    mov y, osr              ; Y = toggle
    pull block              ; OSR = address:command, 16 bits MSB first
; leader: mark 6t (96 ticks), space 2t (32)
    set pins, 1     [31]    ; 32
    set x, 1        [31]    ; 32
lead:
    jmp x--, lead   [15]    ; 2 x 16 = 32  -> 96
    set pins, 0     [31]    ; space 2t
; start bit 1 (M S), mode bits 0 0 0 (S M each)
    set pins, 1     [15]    ; start, mark t
    set pins, 0     [31]    ; start space t + mb2 space t
    set pins, 1     [15]    ; mb2 mark
    set pins, 0     [15]    ; mb1 space
    set pins, 1     [15]    ; mb1 mark
    set pins, 0     [15]    ; mb0 space
    set pins, 1     [15]    ; mb0 mark
; trailer = toggle, halves of 2t (32 ticks)
    mov pins, y     [31]    ; 32
    mov pins, ~y    [30]    ; 31 + the first 'out' below = 32
; 8 address + 8 command bits, MSB first: 1 = mark t, space t; 0 = space t, mark t
dbit:
    out x, 1                ; 1
    mov pins, x     [15]    ; 16  first half
    mov pins, ~x    [13]    ; 14
    jmp !osre, dbit         ; 1  (+ next out 1 = 16)
    nop                     ; 1  (last bit: 14 + 1 + 1 = 16)
; end of frame (52t after the leader start)
endf:
    set pins, 0             ; 1
    set y, 30               ; 1
gap:
    set x, 31               ; 1
gapi:
    jmp x--, gapi   [2]     ; 32 x 3 = 96
    jmp y--, gap            ; 1  -> 31 x 98 = 3038
.wrap
; period = 3 + 832 + 2 + 3038 = 3875 ticks = 242.2 t = 107.6 ms (min 240 t)
