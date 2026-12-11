; PS/2 device-to-host transmitter (the device drives Clock).
; Clock = pin 0 (side-set pindirs, 1 = pull low), Data = pin 1
; (SET_BASE = OUT_BASE = 1, count 1; pindir 1 = pull low). PIN_OUT[1:0] = 0,
; so both lines are open-collector: a 0 bit is a driven low, a 1 a release.
; One byte per TX FIFO word, LSB first (OUT_RIGHT), PULL_THRESH = 8: the OSR
; count counts the 8 data bits (jmp !osre), so X and Y stay free.
; Y bit 0 accumulates the odd parity bit (starts at 1, flips on each 1 bit).
;
; Tick = CLKDIV + 1 = 200 clocks = 4 us at 50 MHz. Every Clock low phase
; is 8 ticks (32 us), every high phase between pulses 8 ticks (32 us),
; period 64 us (15.6 kHz). Data changes 4 ticks (16 us) after the rising
; Clock edge, i.e. 4 ticks (16 us) before the next falling edge.
.program ps2_dev_tx
.side_set 1 pindirs

.wrap_target
    pull block              side 0          ; next byte; Clock released
    set pindirs, 1          side 0 [3]      ; start bit: Data low, 16 us before the first fall
bitloop:
    out x, 1                side 1 [7]      ; Clock low 8 ticks; X = next data bit
    skip !xodd              side 0          ; rise (tick 0 of high)
    mov y, ~y               side 0          ; parity flips on a 1 bit (cancelled on a 0)
    nop                     side 0 [1]      ; ticks 2-3
    mov pindirs, ~x         side 0 [2]      ; tick 4: Data = bit (drive low for 0)
    jmp !osre, bitloop      side 0          ; tick 7; falls through after 8 bits
    nop                     side 1 [7]      ; pulse 9: host reads bit 7
    nop                     side 0 [3]      ; high ticks 0-3
    mov pindirs, ~y         side 0 [3]      ; tick 4: parity bit
    nop                     side 1 [7]      ; pulse 10: parity
    nop                     side 0 [3]      ; high ticks 0-3
    set pindirs, 0          side 0 [3]      ; tick 4: stop bit, Data released
    nop                     side 1 [7]      ; pulse 11: stop
    set y, 1                side 0 [12]     ; Clock high: idle 13 ticks + pull = 56 us before next start
.wrap
