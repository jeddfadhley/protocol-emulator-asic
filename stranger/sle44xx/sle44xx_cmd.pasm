.program sle44xx_cmd
; SLE 4418/28/32/42 command entry (the reader/controller side).
; Pins: CLK = side-set pin, I/O = out_base = set_base (set_count 1, out_count 1).
; RST is held low by the host (not driven here).
; Config: out_right (LSB first), autopull, pull_thresh = 8.
; The host sends three TX words per command: CTRL, ADDR, DATA (low 8 bits).
;
; One command:
;   START  : I/O falls while CLK is high
;   24 bits: I/O changes while CLK is low, the card samples on CLK rising
;   STOP   : I/O low, CLK high, then I/O rises while CLK is high
; Bit time = 20 ticks (CLK low 10, high 10); with CLKDIV = 49 at 50 MHz: 50 kHz.
.side_set 1
.wrap_target
    pull               side 1        ; idle: CLK high, I/O high, wait for CTRL
    set pins, 0        side 1 [9]    ; START: I/O falls while CLK is high
    set y, 23          side 0 [4]    ; CLK falls; 24 bits
bit:
    out pins, 1        side 0 [4]    ; I/O = next bit while CLK is low (autopull)
    nop                side 1 [9]    ; CLK rises: the card samples I/O
    jmp y--, bit       side 0 [4]    ; CLK falls
    set pins, 0        side 0 [4]    ; I/O low while CLK is low
    nop                side 1 [9]    ; CLK high
    set pins, 1        side 1 [9]    ; STOP: I/O rises while CLK is high
.wrap
