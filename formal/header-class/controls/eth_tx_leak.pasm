.program eth_tx_leak
; Failing control, wrong on purpose: eth_tx.pasm with one payload bit that adds a tick.
; The header take (word 1) is where eth_tx.pasm has it.
.side_set 1 pindirs
.trap link_pulse
idle:
    wait 1 flag 0 timeout   side 0   ; host raises flag 0 when a frame is queued
    pull                    side 0   ; bit count - 1
    out y, 16               side 0
    out x, 1                side 0   ; first bit
bit:
    mov pins, ~x            side 1 [1]   ; first half: inverted bit (2.5 ticks)
    mov pins, x late        side 1       ; second half: the bit, from 2.5 ticks
    out x, 1                side 1
    jmp !x, even            side 1       ; leak: a 1 takes one tick more
    nop                     side 1
even:
    jmp y--, bit            side 1
    set pins, 1             side 1 [14]  ; end of frame: 300 ns high (TP_IDL)
    mov y, crc              side 0       ; release the pair
    jmp idle                side 0
link_pulse:                              ; a wait timed out: no frame yet
    jmp y--, idle           side 0
    mov y, crc              side 0
    set pins, 1             side 0
    nop                     side 1 [4]   ; 100 ns normal link pulse (NLP)
    jmp idle                side 0
