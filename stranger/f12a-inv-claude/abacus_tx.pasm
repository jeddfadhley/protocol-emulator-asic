; ABACUS sender (task f12a), engine 0, CLKDIV 0: one tick = one clock = one sample.
; Config: OUT_BASE 0, OUT_COUNT 1 (LINE = pin 0), shift left (MSB first),
; PULL_THRESH 16, no autopull. Data: TX FIFO (fed by DMA) holds, per message,
; the word N (number of channels) followed by the N channel values.
;
; Registers:  ISR = current line level (0 or 0xFFFF), written by `mov pins, isr`
;             CRC V = running check s (kept mod 2^16; only the low 8 bits are sent)
;             CRC H = r, slots still to load: N-1 .. 0 = channels, -1 = check, -2 = CLOSE
;             OSR = digits still to send, 2 bits each, MSB first
;             X, Y = scratch
; Tick counts in the comments are from the pin write that starts the run (tick 1).

gap:
    mov pins, null                 ; GAP falls (tick 1)
    set y, 18                      ; 2
gapw:
    jmp y--, gapw [30]             ; 19 x 31 = 589 ticks -> 3..591
    pull block                     ; 592  N (waits here if no message: GAP just grows)
    mov x, osr                     ; 593
    jmp x--, n1                    ; 594  x = N - 1 (N >= 1)
n1:
    mov osr, x                     ; 595  count digit in OSR[1:0], OSR count 0
    out null, 14                   ; 596  two bits left: the count digit
    mov crc, x                     ; 597
    mov crc, crc swap              ; 598  H = r = N - 1
    mov crc, null                  ; 599  V = s = 0
    mov isr, ~null                 ; 600  level high
    mov pins, isr                  ; SYNC rises (tick 1; GAP was 600)
    set y, 10                      ; 2
syncw:
    jmp y--, syncw [26]            ; 11 x 27 = 297 -> 3..299
    mov isr, ~isr                  ; 300  level low for the count digit
; ---- one digit run: 50 + 25 d ticks from D0 to the next pin write ----
d0:
    mov pins, isr [12]             ; 1..13   the run starts
d1:
    out x, 2                       ; 14      x = d
    mov y, ~x                      ; 15      y = ~d
d3:
    jmp x--, d3 [24]               ; 16..15+25(d+1)
    mov x, crc                     ; s
    mov x, x + x                   ; 2s
    mov x, x + x                   ; 4s
    mov x, x + crc                 ; 5s
    mov x, ~x                      ; -5s-1
    mov x, x + y                   ; -5s-d-2
    mov x, ~x                      ; 5s+d+1
    mov crc, x                     ; s = 5s + d + 1
    mov isr, ~isr                  ; next level
    jmp !osre, d0                  ; 25d+50: next pin write is d0 (tick 1 of next run)
; ---- OSR empty: same pin write, then load the next slot in 13 ticks ----
    mov pins, isr                  ; 1  next run starts (digit or CLOSE)
    mov crc, crc swap              ; 2  V = r, H = s
    mov x, crc                     ; 3  x = r
    skip !xneg                     ; 4
    jmp neg                        ; 5  (cancelled when r >= 0)
    jmp x--, ch1                   ; 6  r - 1
ch1:
    mov crc, x                     ; 7
    mov crc, crc swap              ; 8  V = s, H = r - 1
    pull block                     ; 9  next channel value (already in the FIFO)
    jmp d1 [3]                     ; 10..13 -> d1 at 14, as after d0
neg:
    skip !xodd                     ; 6
    jmp check                      ; 7  r = -1: send the check digits
; r = -2: this run is CLOSE (high), 175 ticks
    nop [31]                       ; 8..39
    nop [31]                       ; 40..71
    nop [31]                       ; 72..103
    nop [31]                       ; 104..135
    nop [31]                       ; 136..167
    jmp gap [7]                    ; 168..175 -> gap falls at 176
check:
    jmp x--, ck1                   ; 8  r = -2
ck1:
    mov crc, x                     ; 9
    mov crc, crc swap              ; 10  V = s, H = -2
    mov osr, crc                   ; 11  OSR = s, count 0
    out null, 8                    ; 12  C = s mod 256: 4 digits left
    jmp d1                         ; 13 -> d1 at 14
