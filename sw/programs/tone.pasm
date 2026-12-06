.program tone
; A square-wave instrument: one note per word, switched on flag 0.
;   [15:12] note length (for `conductor`; ignored here)
;   [11:0]  V = half period - 4, in ticks; 0 = rest (silence)
; Each half of the wave lasts exactly (V + 4) ticks, at any CLKDIV. CLKDIV =
; 49 gives 1 us ticks: notes from 122 Hz (B2) up, tuned to within 2 cents to
; C6.
; Config: side_base = the speaker pin. CRC = the gap of silence before each
;   note, in 16-tick steps minus 1 (312 = 5 ms at 1 us), so repeated notes
;   stay separate.
; Words come from the TX FIFO: from the packet RAM by DMA (music box, with
; `conductor` on the other engine setting flag 0), or from the host (MIDI
; synth: the host pushes a word, then sets flag 0).
;
; Timing (v5 fetch pipeline, docs/isa.md 2.1a): a taken jump costs at least
; 2 ticks at CLKDIV 0, so every timed jump here has a delay of 1 (2 ticks at
; any CLKDIV) and the count loops take 2 ticks per pass. Y counts H = V / 2
; (ISR holds it), and V's lowest bit picks one of two copies of the wave
; loop: the odd copy has one more tick in each half. Even V = 2H:
;   low  = jmp next (cancelled, 1) + mov 1 + 2 (H + 1) = 2H + 4
;   high = mov 1 + 2 (H + 1) + skip 1                  = 2H + 4
; Odd V = 2H + 1:
;   low  = jmp odd 2 + mov 1 + 2 (H + 1)               = 2H + 5
;   high = mov 2 + 2 (H + 1) + skip 1                  = 2H + 5
; From the flag to the first low half: 11 ticks (12 for an odd V at
; CLKDIV 0, where the jump to the odd copy costs 2) plus the gap,
; 16 (CRC + 1) ticks.
.pipelined
.side_set 1
.define NEXT 0
next:
    wait 1 flag NEXT    side 0      ; the next note (clears the flag)
    pull                side 0
    out null, 4         side 0      ; the length is the conductor's
    out x, 12           side 0      ; X = V
    mov y, crc          side 0
gap:
    jmp y--, gap        side 0 [15] ; a short silence between notes
    jmp !x, next        side 0      ; a rest: silent until the next note
    mov osr, x          side 0
    out null, 4         side 0
    out isr, 11         side 0      ; ISR = H = V / 2
    skip !xodd          side 0
    jmp odd             side 0      ; odd V: the copy with the extra ticks
.wrap_target
    mov y, isr          side 0      ; low half (even V): 2H + 4 ticks
e_lo:
    jmp y--, e_lo       side 0 [1]
    mov y, isr          side 1      ; high half: 2H + 4 ticks
e_hi:
    jmp y--, e_hi       side 1 [1]
    skip !flag NEXT     side 1      ; flag 0: on to the next note
    jmp next            side 0      ; (cancelled: the first tick of the low half)
.wrap
odd:
    mov y, isr          side 0      ; low half (odd V): 2H + 5 ticks
o_lo:
    jmp y--, o_lo       side 0 [1]
    mov y, isr          side 1 [1]  ; high half: 2H + 5 ticks
o_hi:
    jmp y--, o_hi       side 1 [1]
    skip flag NEXT      side 1      ; flag 0 cancels the loop jump: next note
    jmp odd             side 0 [1]  ; (the first 2 ticks of the low half)
    jmp next            side 0
