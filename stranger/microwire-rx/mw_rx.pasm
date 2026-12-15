; Microwire listener (EEPROM side), engine 0, CLKDIV 0 (one tick per clock).
; Pins: CS = 8 (ui_in[0], JMP_PIN), SK = 9 (ui_in[1]), DI = 10 (ui_in[2], IN_BASE).
; No output pins are ever written.
;
; Output words (RX FIFO -> RX DMA -> packet RAM ring):
;   every word starts with a sentinel 1 bit, then up to 15 message bits, MSB first.
;   bit 15 set   : a full word: 15 message bits in bits 14..0, the message goes on.
;   bit 15 clear : the message's last word: the bits below the highest 1 (the sentinel).
; A frame without a start bit (ready/busy poll) produces nothing.

.program mw_rx
.wrap_target
idle:
    wait 1 gpio 8           ; CS rises
hunt:                       ; look for the start bit: first SK rise with DI high
    wait 0 gpio 9
    wake !pin               ; ...or give up when CS falls
    wait 1 gpio 9
    jmp pin, hunt_bit       ; CS still high: this was an SK rise
    jmp idle                ; CS fell: no start bit in this frame (status poll)
hunt_bit:
    mov x, pins             ; bit 0 = DI
    skip xodd
    jmp hunt                ; DI low: leading zero, not a start bit
    set x, 1                ; X = 1: the sentinel source
    in x, 1                 ; sentinel of the first word
    set y, 14               ; 15 message bits per word
bit:
    wait 0 gpio 9
    wake !pin
    wait 1 gpio 9           ; SK rise, or CS fall
    jmp pin, take
    push block              ; CS fell: the last (partial) word, bit 15 clear
    jmp idle
take:
    in pins, 1              ; DI at the rising SK edge
    jmp y--, bit
    push block              ; full word: sentinel + 15 bits, bit 15 set
    in x, 1                 ; next word's sentinel
    set y, 14
    jmp bit
.wrap
