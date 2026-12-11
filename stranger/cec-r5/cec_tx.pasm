.program cec_tx
; HDMI-CEC initiator, engine 0, CEC line on pin 0 (open drain).
; Config: CLKDIV 999 -> 1 tick = 1000 clocks = 20 us at 50 MHz.
;   SET_BASE 0, SET_COUNT 1, PIN_OUT[0] = 0: set pindirs,1 pulls low, 0 releases.
;   OUT/IN shift left (MSB first), no autopull/autopush, PULL_THRESH 16.
; Host words: header word = (len(data) << 8) | (src << 4 | dst), then one
;   word per data byte (byte in bits 7..0).
; Ticks below: tN = N ticks after the current bit's falling edge.
;   start bit: low 185 (3.7 ms), period 225 (4.5 ms)
;   data bit 1: low 30 (0.6 ms), 0: low 75 (1.5 ms), period 120 (2.4 ms)
;   ACK falling edge -> next start falling edge: 989 ticks (19.78 ms)
; Registers: Y = data blocks still to send after the current block.
;   OSR holds the current block's 10 bits (8 info, EOM, ACK=1) at the top.

eof:                        ; also the entry point: >= 12 ms of idle at power-up
    set x, 27               ; t78 after the last ACK falling edge
wloop:
    jmp x--, wloop [31]     ; 28 x 32 = 896 ticks (t79..t974)
    jmp frame               ; t975
frame:
    pull block              ; t976 (later if the host has nothing yet)
    out y, 8                ; Y = number of data bytes
    out x, 8                ; X = header byte (src << 4 | dst)
    in x, 8                 ; ISR <- 8 information bits
    set x, 0
    skip x!=y               ; EOM = 1 when no data block follows
    set x, 1
    in x, 1                 ; EOM
    set x, 1
    in x, 1                 ; ACK sent as logical 1
    mov osr, isr            ; block in OSR bits 9..0, count 0
    out null, 6             ; drop the 6 stale bits: 10 bits left
    ; ---- start bit ----   ; its falling edge is t0 (t989 after last ACK)
    set pindirs, 1 [31]     ; t0..t31  line low
    set x, 3                ; t32
sloop:
    jmp x--, sloop [31]     ; 4 x 32 = 128 ticks (t33..t160)
    nop [23]                ; t161..t184
    set pindirs, 0 [31]     ; t185 release (low 3.7 ms), t185..t216
    out x, 1 [6]            ; t217..t223 first header bit
    jmp bitlow              ; t224 -> first bit falls at t225 (4.5 ms)

    ; ---- bit loop ----
bitnext:
    out x, 1 [31]           ; t77..t108 next bit
    nop [10]                ; t109..t119
bitlow:
    set pindirs, 1 [28]     ; t0..t28 line low
    skip !xodd              ; t29 bit 0: cancel the early release
    set pindirs, 0 [31]     ; t30 release for a 1 (0.6 ms), t30..t61
    nop [12]                ; t62..t74
    set pindirs, 0          ; t75 release for a 0 (1.5 ms)
    jmp !osre, bitnext      ; t76 more bits in this block
    ; ---- block done (t77 after the ACK bit's falling edge) ----
    jmp !y, eof             ; t77 last block: signal free time
    jmp y--, dnext          ; t78 count this block (Y != 0 here)
dnext:
    pull block              ; t79 next data byte (host keeps the FIFO filled)
    mov x, osr              ; t80
    in x, 8                 ; t81 8 information bits
    set x, 0                ; t82
    skip x!=y               ; t83 EOM = 1 on the last block
    set x, 1                ; t84
    in x, 1                 ; t85 EOM
    set x, 1                ; t86
    in x, 1                 ; t87 ACK = 1
    mov osr, isr            ; t88
    out null, 6             ; t89
    out x, 1 [28]           ; t90..t118 first bit of the block
    jmp bitlow              ; t119 -> falls at t120
