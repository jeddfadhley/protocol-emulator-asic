.program conductor
; The music box's timekeeper. It reads the same note words as `tone` (both
; engines' DMA channels stream the same packet RAM), waits for each note's
; length and then sets flag 0, which moves `tone` on to the next note.
;   [15:12] length - 1, in steps (1-16 steps: a 16th note to a whole note)
; One step lasts 2 * (CRC + 3) ticks, at any CLKDIV, and a note of S steps
; S * 2 * (CRC + 3) + 3 ticks. CLKDIV and CRC set the tempo. With
; CLKDIV = 249 (5 us ticks) a step is (CRC + 3) * 10 us: CRC = 12497 is
; 125 ms, a 16th note at 120 bpm.
; The host sets flag 0 when it starts both engines, so the first note
; plays at once.
;
; Timing (v5 fetch pipeline, docs/isa.md 2.1a): a taken jump costs at least
; 2 ticks at CLKDIV 0, so the jumps have a delay of 1 (2 ticks at any
; CLKDIV): a step is mov 2 + 2 (CRC + 1) + jmp 2. (v4: a step was CRC + 3
; ticks, at CLKDIV 499.)
.pipelined
.define NEXT 0
.wrap_target
    pull                    ; this note's word
    out y, 4                ; its length - 1, in steps
step:
    mov x, crc          [1]
tick:
    jmp x--, tick       [1]
    jmp y--, step       [1]
    set flag, NEXT
.wrap
