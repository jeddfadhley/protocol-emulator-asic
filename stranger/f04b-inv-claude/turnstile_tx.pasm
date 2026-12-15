; TURNSTILE sender, engine 0, CLKDIV 0 (1 tick = 1 clock = 20 ns).
; One step every 50 ticks. Pins: OUT_BASE 0, OUT_COUNT 2 (A = pin 0, B = pin 1).
; Config: IN_RIGHT, OUT_RIGHT, PULL_THRESH 8, X = 0x3333 at restart.
;
; Wire state lives in ISR as a period-4 pattern; its low two bits are (B, A).
; Idle (1,1) is ISR = 0x3333. With IN_RIGHT, `in isr, n` rotates ISR right
; by n: rotate 1 = R step, rotate 3 = F step, rotate 4 = no change.
;
; Registers during a frame:
;   OSR  bits of the current frame byte (LSB first); count 8 = byte done
;   ISR  wire pattern
;   X    the current bit (temporary)
;   Y    zeros still allowed before a stuffed 1 (2, 1, 0)
;   CRC V = check c (low 8 bits valid), CRC H (CRC_X) = K, bytes left:
;        K >= 1 data bytes left, K = 0 next is C, K = -1 next is closing
; Host words (via DMA): word 0 = addr | len << 8, then one data byte per word.
;
; Page 0 holds the timed body; page 1 the start, gap and opening turn.
; Tick numbers in comments count from the previous EDGE (the `mov pins`).

    ljmp init                   ; restart: words 0-1

    ; ---- body: one data bit per step ----
bit:                            ; entered 46 ticks after the previous edge
    out x, 1                    ; 46  next bit
    in isr, 1                   ; 47  R
    skip !xodd                  ; 48
    in isr, 2                   ; 49  1: two more = F
    mov pins, isr               ; EDGE (tick 0)
    skip !xodd                  ; 1
    set y, 3                    ; 2   a 1 bit restarts the zero count
    jmp y--, nost               ; 3   third zero in a row: stuff
    nop [31]                    ; 4..35
    set y, 2 [12]               ; 36..48
    in isr, 3                   ; 49  stuffed 1 = F
    mov pins, isr               ; EDGE (tick 0)
    jmp nost [2]                ; 1..3
nost:
    jmp !osre, bitpad           ; 4
    ; ---- byte done: load the next frame byte ----
    mov crc, crc swap           ; 5   V = K
    mov x, crc                  ; 6
    jmp x--, be1                ; 7   X = K - 1
be1:
    mov crc, x                  ; 8   K = K - 1
    mov crc, crc swap           ; 9   V = c
    skip xneg                   ; 10
    jmp ldata                   ; 11  K >= 1: data byte
    skip !xodd                  ; 12
    jmp ldc                     ; 13  K was 0: check byte
    ; K was -1: closing turn R R R R
    set x, 3 [19]               ; 14..33
clp2:
    nop [14]                    ; 34..48
    in isr, 1                   ; 49  R
    mov pins, isr               ; EDGE
    jmp x--, clp                ; 1
    ; ---- parking: F until (1,1) ----
park:
    mov osr, ~isr               ; 2
    out y, 2                    ; 3   Y = inverted (B, A)
    ljmp !y, gap                ; 4, 5  at (1,1): done
    nop [31]                    ; 6..37
    nop [10]                    ; 38..48
    in isr, 3                   ; 49  F
    mov pins, isr               ; EDGE
    jmp park                    ; 1
clp:
    nop [30]                    ; 2..32
    jmp clp2                    ; 33
bitpad:
    nop [31]                    ; 5..36
    jmp bit [8]                 ; 37..45, bit at 46
ldata:                          ; 12
    mov osr, isr                ; 12  save the wire pattern
    in crc, 8                   ; 13
    in crc, 8                   ; 14  ISR = c | c << 8
    in null, 7                  ; 15  low byte = rotl(c), bit 8 junk
    mov x, isr                  ; 16
    mov isr, osr                ; 17  wire pattern back
    pull block                  ; 18  data byte (DMA keeps the FIFO full)
    mov x, x + osr              ; 19  c = rotl(c) + byte (low 8 bits)
    mov crc, x                  ; 20
    jmp bit [24]                ; 21..45
ldc:                            ; 14
    mov osr, crc                ; 14  C: OSR = c (its 8 low bits are sent)
    jmp bit [30]                ; 15..45

    ; filler up to word 63 (never executed)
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

    ; ---- page 1 ----
init:                           ; word 64
    mov isr, x                  ; ISR = 0x3333 (host sets X at setup)
gap:                            ; about 3,100 ticks (62 us) without an edge
    set y, 2
g0:
    set x, 31
gl:
    jmp x--, gl [31]
    jmp y--, g0

    ; ---- next message ----
    pull block                  ; word 0
    out x, 8                    ; X = addr
    out y, 8                    ; Y = len
    mov crc, y                  ; K = len
    mov crc, crc swap           ; H = K
    mov x, x + x
    mov x, x + x
    mov x, x + x
    mov x, x + x                ; X = addr * 16
    mov x, x + y                ; X = header byte H
    mov crc, x                  ; c = rotl(0) + H = H
    mov osr, x                  ; first frame byte, count 0
    set y, 2                    ; zero run count 0
    set x, 3                    ; 4 opening steps

    ; ---- opening turn: F F F F ----
op:
    in isr, 3                   ; 49  F
    mov pins, isr               ; EDGE
    jmp x--, oppad              ; 1
    nop [31]                    ; 2..33
    ljmp bit [10]               ; 34, 35..45: bit at 46
oppad:
    nop [31]                    ; 2..33
    jmp op [14]                 ; 34..48
