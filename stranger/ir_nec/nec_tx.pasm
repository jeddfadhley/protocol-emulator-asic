.program nec_tx
; NEC infrared remote transmitter (demodulated envelope, active low:
; the line idles high, a "mark" (IR burst) is low).
;
; One tick = 1/16 of the NEC unit T = 562.5 us, so CLKDIV = clk * T / 16 - 1
; (34 at 1 MHz: unit = 560 clocks; 1757 at 50 MHz: unit = 28128 clocks).
;
; Frame: 16T mark, 8T space, 32 bits LSB first (T mark, then T space for 0
; or 3T space for 1), a T stop mark, then >= 38 ms of idle (the gap).
; The 32 bits are addr, ~addr, cmd, ~cmd: the firmware makes the inverted
; bytes itself, the host only sends the word addr | cmd << 8.
; Repeat code: the host sets event flag 0 while the engine is idle (FIFO
; empty): 16T mark, 4T space, T stop mark, then the same gap.
;
; Config: set_base = the IR pin, set_count = 1, out_right, in_right.
; Registers: OSR = bits being sent, ISR = the saved word, X = current bit,
; Y = loop counter.
.wrap_target
idle:
    wake txdata
    wait 1 flag 0               ; a repeat request (flag 0) or a frame word
    skip !txdata
    jmp frame                   ; a word is waiting: send a frame
    ; ---- repeat code ----
    set pins, 0      [31]       ; 9 ms mark: 32 ...
    set y, 5         [31]       ; ... + 32 ...
rmark:
    jmp y--, rmark   [31]       ; ... + 6 x 32 = 256 ticks
    set pins, 1      [31]       ; 2.25 ms space: 32 ...
    nop              [30]       ; ... + 31 ...
    jmp stop                    ; ... + 1 = 64 ticks
frame:
    pull                        ; OSR = addr | cmd << 8
    mov isr, osr                ; keep a copy for the inverted bytes
    set pins, 0      [31]       ; leader 9 ms mark: 256 ticks as above
    set y, 5         [31]
lmark:
    jmp y--, lmark   [31]
    set pins, 1      [31]       ; leader 4.5 ms space: 32 + 32 + 2 x 32 = 128
    set y, 1         [31]
lspace:
    jmp y--, lspace  [31]
    ; ---- byte 0: addr (OSR as pulled) ----
    set pins, 0                 ; mark of bit 0: 1 + 13 + 1 here ...
    set y, 7         [12]
    jmp m0
b0: set pins, 0      [14]       ; mark: 15 ...
m0: out x, 1                    ; ... + 1 = 16 ticks
    set pins, 1      [13]       ; space: 14 ...
    jmp !x, z0                  ; ... + 1 ...
    nop              [31]       ; ... (+ 32 for a 1) ...
z0: jmp y--, b0                 ; ... + 1 = 16 (0) or 48 (1) ticks
    ; ---- byte 1: ~addr ----
    set pins, 0
    mov osr, ~isr
    set y, 7         [11]
    jmp m1
b1: set pins, 0      [14]
m1: out x, 1
    set pins, 1      [13]
    jmp !x, z1
    nop              [31]
z1: jmp y--, b1
    ; ---- byte 2: cmd ----
    set pins, 0
    in null, 8                  ; ISR >>= 8 (in_right): ISR = cmd
    mov osr, isr
    set y, 7         [10]
    jmp m2
b2: set pins, 0      [14]
m2: out x, 1
    set pins, 1      [13]
    jmp !x, z2
    nop              [31]
z2: jmp y--, b2
    ; ---- byte 3: ~cmd ----
    set pins, 0
    mov osr, ~isr
    set y, 7         [11]
    jmp m3
b3: set pins, 0      [14]
m3: out x, 1
    set pins, 1      [13]
    jmp !x, z3
    nop              [31]
z3: jmp y--, b3
stop:
    set pins, 0      [15]       ; stop mark: 16 ticks
    set pins, 1      [31]       ; gap: 32 + 32 + 32 x 32 = 1088 ticks (38.25 ms)
    set y, 31        [31]
gap:
    jmp y--, gap     [31]
.wrap
