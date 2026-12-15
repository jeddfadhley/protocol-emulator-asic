.program tlc5620
; TLC5620 serial controller: 11-bit commands A1 A0 RNG D7..D0, MSB first.
; DATA changes with the CLK rising edge; the DAC (and the decoder) samples
; it on the CLK falling edge. After 11 bits LOAD pulses low to latch.
; LDAC is driven low by this program (set pins writes LOAD and LDAC), so
; every load updates the output at once.
; Config: side_base = CLK, out_base = DATA, out_count = 1,
;         set_base = LOAD, set_count = 2 (LOAD, LDAC), MSB-first OUT.
; Host: each TX FIFO word carries the command in bits 15..5.
.side_set 1
.wrap_target
    pull            side 0          ; wait for a command, CLK low
    set x, 10       side 0
    set pins, 1     side 0          ; LOAD high, LDAC low
bit:
    out pins, 1     side 1 [1]      ; data out, CLK rises
    jmp x--, bit    side 0 [1]      ; CLK falls: bit sampled
    set pins, 0     side 0 [1]      ; LOAD falls: latch (LDAC stays low)
    set pins, 1     side 0          ; LOAD back high
.wrap
