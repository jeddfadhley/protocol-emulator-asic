.program synth
; The MIDI synth's voice: a square wave over the whole MIDI range (8 Hz to
; 12.5 kHz), switched on flag 0. One word per note:
;   [15:12] M, [11:0] X: each half of the wave lasts (M + 1) * (X + 5) + 3
;   ticks, at any CLKDIV. X = 0 is a rest (silence).
; CLKDIV = 49 gives 1 us ticks. High notes use M = 0 (1-tick steps, so the
; tuning is fine); low notes repeat the count M + 1 times, which reaches
; 65 ms half waves: lower than a piano's bottom A (27.5 Hz). The host picks
; the best M and X (music.synth_word); every MIDI note is within 15 cents,
; and A0-C8 (the piano) within 7 (a hundredth of a semitone is a cent).
; A new note starts at the end of a whole wave, so the wave never glitches.
; The host pushes the word, then sets flag 0. Registers: ISR = M,
; CRC = K = X / 2.
;
; Timing (v5 fetch pipeline, docs/isa.md 2.1a): a taken jump costs at least
; 2 ticks at CLKDIV 0, so every timed jump has a delay of 1 (2 ticks at any
; CLKDIV) and the count loop takes 2 ticks per pass. X's lowest bit picks
; one of two copies of the wave loop. One repeat of the count:
;   even X = 2K:     mov x, crc 1 + 2 (K + 1) + jmp y-- 2     = X + 5
;   odd X = 2K + 1:  mov x, crc [1] 2 + 2 (K + 1) + jmp y-- 2 = X + 5
; Each half adds 3 ticks: even, the cancelled jmp next and mov [1] (low),
; mov [1] and skip (high); odd, jmp odd [1] and mov (low), mov [1] and skip
; (high). (v4: each half was (M + 1) * (X + 3) + 3 ticks.)
.pipelined
.side_set 1
.define NEXT 0
next:
    wait 1 flag NEXT    side 0      ; the next note (clears the flag)
    pull                side 0
    out isr, 4          side 0      ; M: how many times to repeat the count
    out x, 12           side 0      ; X
    jmp !x, next        side 0      ; a rest: silent until the next note
    mov osr, x          side 0
    out null, 4         side 0
    out y, 11           side 0
    mov crc, y          side 0      ; CRC = K = X / 2
    skip !xodd          side 0
    jmp odd             side 0      ; odd X: the copy with the extra ticks
.wrap_target
    mov y, isr          side 0 [1]  ; low half: 3 + (M + 1) * (X + 5) ticks
e_lo_rep:
    mov x, crc          side 0
e_lo:
    jmp x--, e_lo       side 0 [1]
    jmp y--, e_lo_rep   side 0 [1]
    mov y, isr          side 1 [1]  ; high half: 2 + (M + 1) * (X + 5) + 1
e_hi_rep:
    mov x, crc          side 1
e_hi:
    jmp x--, e_hi       side 1 [1]
    jmp y--, e_hi_rep   side 1 [1]
    skip !flag NEXT     side 1      ; flag 0: on to the next note
    jmp next            side 0      ; (cancelled: the first tick of the low half)
.wrap
odd:
    mov y, isr          side 0      ; low half: 3 + (M + 1) * (X + 5) ticks
o_lo_rep:
    mov x, crc          side 0 [1]
o_lo:
    jmp x--, o_lo       side 0 [1]
    jmp y--, o_lo_rep   side 0 [1]
    mov y, isr          side 1 [1]  ; high half: 2 + (M + 1) * (X + 5) + 1
o_hi_rep:
    mov x, crc          side 1 [1]
o_hi:
    jmp x--, o_hi       side 1 [1]
    jmp y--, o_hi_rep   side 1 [1]
    skip flag NEXT      side 1      ; flag 0 cancels the loop jump: next note
    jmp odd             side 0 [1]  ; (the first 2 ticks of the low half)
    jmp next            side 0
