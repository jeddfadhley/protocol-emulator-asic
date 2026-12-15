.program am230x_ctrl
; AM230x/DHTxx controller (the MCU side): the start signal.
; Open drain on one pin: PIN_OUT stays 0, pindirs 1 = pull the line low.
; Config: set_base = the line, set_count = 1. Tick = 2 us (CLKDIV 99 at 50 MHz).
; Each TX FIFO word (any value) requests one reading.
.wrap_target
    pull                    ; wait for a request from the host
    set pindirs, 1          ; start: pull the line low ...
    set x, 15
hold:
    jmp x--, hold    [31]   ; ... 16 x 32 ticks: 1 + 1 + 512 = 514 ticks = 1.028 ms low
    set pindirs, 0          ; release: the sensor answers
    wait 1 flag 0           ; until the sensor has sent its 40 bits
.wrap
