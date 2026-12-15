; Maple bus monitor (receive only), engine 0, CLKDIV 0 (50 MHz).
; SDCKA = pin 8 (ui_in[0]), SDCKB = pin 9 (ui_in[1]).
; Config: IN_BASE = 9 (so `in pins, 1` reads SDCKB and bit 15 of PINS is
; SDCKA), JMP_PIN = 9, MSB-first IN, autopush at 16, PULL_THRESH 16, no
; autopull. The OSR count is the pair counter, Y the block counter
; (length byte), X a scratch register.
;
; Frame bits come in pairs: even bit = SDCKA falls, SDCKB is the data;
; odd bit = SDCKB falls, SDCKA is the data. A frame carries
; 32 + 32*len + 8 bits = 4 pairs (length byte) + 16*(len+1) pairs.
; The RX FIFO gets 16-bit words: (len<<8|sender), (recipient<<8|command),
; then two words per data word (b0<<8|b1), (b2<<8|b3). The checksum byte
; is received and dropped.

.program maple_rx
.wrap_target
frame:
    mov isr, null           ; drop the checksum byte (ISR count 0)
    wait 1 gpio 9           ; SDCKB high: end pattern over / bus idle
    wait 1 gpio 8
    wait 0 gpio 8           ; SDCKA falls ...
    jmp pin, start          ; ... with SDCKB high: start pattern
    jmp frame
start:
    wait 1 gpio 8           ; SDCKA rises: start pattern done
    mov osr, null           ; OSR count 0
    out null, 12            ; count 12: 4 pairs to go
lenpair:
    wait 1 gpio 8
    wait 0 gpio 8           ; even bit clock: SDCKA falls
    in pins, 1              ; data = SDCKB
    wait 1 gpio 9
    wait 0 gpio 9           ; odd bit clock: SDCKB falls
    mov x, ::pins           ; X bit 0 = SDCKA
    in x, 1
    out null, 1
    jmp !osre, lenpair
    mov y, isr              ; Y = length byte (number of data words)
block:
    mov osr, null           ; 16 pairs = 32 bits per block
pair:
    wait 1 gpio 8
    wait 0 gpio 8
    in pins, 1
    wait 1 gpio 9
    wait 0 gpio 9
    mov x, ::pins
    in x, 1
    out null, 1
    jmp !osre, pair
    jmp y--, block          ; len+1 blocks: header rest + data + checksum
.wrap
