.program am230x_sensor
; AM230x/DHTxx sensor side: response + 40 data bits, checksum made on chip.
; Open drain on one pin: PIN_OUT stays 0, pindirs 1 = pull the line low.
; Config: set_base = out_base = in_base = the line, set_count = 1,
;         IN_RIGHT (ISR shifts right), OUT MSB first, PULL_THRESH 16, no autopull.
; Tick = 2 us (CLKDIV 99 at 50 MHz). The host queues two words per reading
; (humidity, temperature) BEFORE the controller asks for the reading.
; Bit: low 46 us (50 us after the last bit of a word), high 30 us (0) or 66 us (1).
; Raises flag 0 when the frame is done.
.wrap_target
    wait 0 pin 0                ; the controller's start signal ...
    wait 1 pin 0         [14]   ; ... ends; answer 15 ticks (30 us) later
; response low, 40 ticks (80 us); meanwhile load both words and sum the bytes
    set pindirs, 1       [20]   ; 21
    pull                        ; OSR = w1 (humidity)
    mov y, osr                  ; Y = w1: its low byte is in Y[7:0]
    mov isr, osr
    in null, 8                  ; ISR = w1 >> 8 (shift right)
    mov y, y + isr              ; + high byte
    mov x, osr                  ; X = w1
    pull                        ; OSR = w2 (temperature)
    mov y, y + osr              ; + low byte of w2 (bits 8+ do not matter)
    mov isr, osr                ; 9 ticks so far after the set
    in null, 8           [9]    ; ISR = w2 >> 8; 10 -> 40
; response high, 40 ticks (80 us)
    set pindirs, 0              ; release
    mov y, y + isr              ; Y[7:0] = checksum
    mov isr, ~osr               ; ISR = ~w2
    mov osr, ~x                 ; OSR = ~w1 (pindir = ~bit), count 0
    mov x, isr           [31]   ; X = ~w2
    nop                  [3]    ; 1+1+1+1+32+4 = 40
; low before the first bit: 23 ticks (46 us)
    set pindirs, 1       [22]
bit1:                           ; humidity, 16 bits MSB first
    set pindirs, 0       [14]   ; high 15 ticks (30 us) ...
    out pindirs, 1       [17]   ; ... then a 0 pulls low, a 1 stays high 18 more (66 us)
    set pindirs, 1       [21]   ; low: 22 + 1 = 23 ticks (46 us)
    jmp !osre, bit1
    mov osr, x                  ; OSR = ~w2; this low is 25 ticks (50 us)
    nop
bit2:                           ; temperature, 16 bits
    set pindirs, 0       [14]
    out pindirs, 1       [17]
    set pindirs, 1       [21]
    jmp !osre, bit2
    mov osr, ~y                 ; checksum in OSR[7:0], inverted
    out null, 8                 ; skip the high byte; low is 25 ticks
bit3:                           ; checksum, 8 bits
    set pindirs, 0       [14]
    out pindirs, 1       [17]
    set pindirs, 1       [21]
    jmp !osre, bit3
    nop                  [1]    ; last low: 25 ticks (50 us)
    set pindirs, 0              ; release the line: end of frame
    set flag, 0                 ; tell the controller
.wrap
