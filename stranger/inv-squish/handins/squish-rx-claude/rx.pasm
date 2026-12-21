; squish-rx receiver, engine 0, CLKDIV 0 (one tick per sample).
; Config: IN_BASE 8 (ui_in[0] = DATA), PULL_THRESH 9, no autopush/autopull,
; TIMEOUT 90, MAC owned by engine 0, RX DMA channel 0 into packet RAM.
;
; Registers:
;   CRC  ~TIME read 3 ticks after the previous flip's wait completed
;   Y    state: p (length of the symbol before, 9..15), or 0 = "next must be
;        12 and carries no data" (after the first flip, or after a wall 8/16)
;   ISR  data bits, MSB first; pushed by hand after 8 bits
;   OSR  its count is the bit counter: 1 at a byte start, 9 = byte complete
;   RAM[1] byte counter (MAC inc)
;   flag 0: in the post-message gap check; flag 1: message in error
; RX words: 0..255 a data byte; 0xFFFF end of a good message;
;           0xFFFE end of a message with an error.
.trap ended
idle:
    set y, 0
    set x, 1
    mput mac.pw, x
    mput mac.wr, y              ; byte counter = 0
    mov osr, null
    out null, 1                 ; bit counter at 1
    mov isr, null
    wait any edge 0 [2]         ; first flip of a message (no timeout)
    mov crc, ~time              ; same tick offset as in sym
sym:
    wait any edge 0 timeout     ; next flip, or trap -> ended (message over)
    mov x, crc
    mov x, x + time             ; X = d - 2
    mov crc, ~time
    mput mac.rd, x              ; T1[d - 2] -> n, or 0 = timing error
    jmp !y, wall
    mov x, y                    ; X = p
    mget y, mac.rdq             ; Y = n
    jmp x--, c1                 ; X = p - 1
c1: jmp x!=y, not0
    in null, 1                  ; n = p - 1: bit 0
    jmp bitdone
not0:
    mov x, ~x                   ; ~(p - 1)
    jmp x--, c2                 ; ~p
c2: jmp x--, c3                 ; ~(p + 1)
c3: mov y, ~y                   ; ~n
    jmp x!=y, error             ; neither p - 1 nor p + 1
    mov y, ~y                   ; Y = n = p + 1
    mov x, ~null
    in x, 1                     ; bit 1
bitdone:
    set x, 8
    jmp x!=y, nw8
    set y, 0                    ; wall: next is a snap
nw8:
    set x, 16
    jmp x!=y, nw16
    set y, 0
nw16:
    out null, 1
    jmp !osre, sym
    push                        ; a whole byte
    mov osr, null
    out null, 1
    set x, 1
    mput mac.inc, x             ; bytes += 1
    jmp sym
wall:
    mget x, mac.rdq             ; X = n
    set y, 12
    jmp x!=y, error             ; reference / snap must be 12
    jmp sym
error:
    set flag, 1
errloop:
    wait any edge 0 timeout     ; skip the rest of the message
    jmp errloop
; pad: the end-of-message handler runs from word 64 (page 1)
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
ended:                          ; trap: no flip for ~90 ticks
    skip !flag 0
    jmp gapok                   ; the gap wait timed out: idle confirmed
    skip !flag 1
    jmp bad
    jmp !y, bad                 ; ended on 8/16, or a lone flip
    out null, 7
    jmp !osre, bitsok           ; count was 1: bits a multiple of 8
    jmp bad
bitsok:
    set x, 1
    mput mac.rd, x
    mget x, mac.rdq             ; bytes
    jmp !x, bad                 ; no data
    set y, 17
    skip x<y
    jmp bad                     ; more than 16 bytes
    mov isr, ~null
    push                        ; 0xFFFF: good end
    jmp gap
bad:
    clr flag, 1
    set x, 1
    mov isr, ~x
    push                        ; 0xFFFE: error end
gap:
    set flag, 0
    wait any edge 0 timeout     ; a flip now is a spacing of 82..249: error
    clr flag, 0
    set flag, 1                 ; skip it; its end pushes another 0xFFFE
    ljmp errloop
gapok:
    clr flag, 0
    ljmp idle
