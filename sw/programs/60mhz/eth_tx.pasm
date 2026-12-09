.program eth_tx
; 60 MHz, CLKDIV 0. Three clocks per Manchester half, both writes early.
; Host image, pin assignments and CRC setup match the 50 MHz program.
.define IDLE_ENTRY 5                ; PC 5: normal request. PC 1: trigger pair.
.side_set 1 pindirs
.trap link_pulse
    jmp IDLE_ENTRY          side 0
prime:                               ; PC 1, selected only for eth_trigger
    wait 1 flag 7 timeout   side 0   ; reserve TX while the gap is counting
    pull                    side 0   ; fetch the staged count before fire
    wait 1 flag 0           side 0   ; no NLP timeout while reserved
    jmp count               side 0   ; same slot as normal TX's pull
idle:                                ; PC 5
    wait 1 flag 0 timeout   side 0   ; host raises flag 0 when a frame is queued
    pull                    side 0   ; bit count - 1
count:
    out y, 16               side 0
    out x, 1                side 0   ; first bit
bit:
    mov pins, ~x            side 1 [2]   ; first half: inverted bit (3 ticks)
    mov pins, x             side 1       ; second half: the bit, from 3 ticks
    out x, 1                side 1
    jmp y--, bit            side 1
    set pins, 1             side 1 [15]
    nop                     side 1 [1]   ; end of frame: 300 ns high (TP_IDL)
    set y, 31               side 0       ; release TD, enforce IFG for queued frames
gap:
    nop                     side 0 [15]
    jmp y--, gap            side 0 [1]   ; 32 x (16 + 2) = 576 clocks
    mov y, crc              side 0       ; restore the NLP divider
    jmp IDLE_ENTRY          side 0
link_pulse:                              ; a wait timed out: no frame yet
    jmp y--, IDLE_ENTRY     side 0
    mov y, crc              side 0
    set pins, 1             side 0
    nop                     side 1 [5]   ; 100 ns normal link pulse (NLP)
    jmp IDLE_ENTRY          side 0
