.program morse_tx
; Morse keyer. One Morse unit = 32 ticks; CLKDIV sets the tick.
; The line (SET_BASE, set_count 1) idles low; key down = high.
; Each TX FIFO word is one character, MSB first (shift left):
;   [15:13] number of elements - 1
;   next n bits: the elements, 1 = dah (3 units), 0 = dit (1 unit)
;   next bit: 1 = end of word, 0 = a letter gap (3 units) follows
;   next bit (only after an end of word): 1 = end of message (12.5 units
;   gap), 0 = a word gap (7 units)
; Timing (ticks): mark = 32 or 96, gap inside a letter = 32,
; gap after a letter = 96 (32 + 62 + 2), after a word = 224 (32 + 190 + 2),
; after a message = 400 (224 + 176). 12.5 units sits between the decoder's
; 5-unit timeouts, so its timeout never falls on the next key-down edge.
; If the FIFO is empty the line just stays low (the host keeps it fed).
.wrap_target
    pull                    ; 1 tick (letter gap includes it)
    out x, 3                ; 1 tick: X = elements - 1
elem:
    set pins, 1     [9]     ; key down              10
    out y, 1        [9]     ; Y = 1 for a dah       10
    jmp !y, dit     [11]    ;                       12  -> 32 for a dit
    nop             [31]    ; dah: + 64 ticks       32
    nop             [31]    ;                       32  -> 96
dit:
    set pins, 0     [29]    ; key up                30
    jmp x--, elem   [1]     ;                        2  -> 32 between elements
    out y, 1        [29]    ; end-of-word flag      30
    jmp !y, lgap    [29]    ;                       30  -> 62 with lgap
    out y, 1        [31]    ; end-of-message flag   32
    jmp !y, wgap    [31]    ;                       32
    nop             [31]    ; message: + 176 ticks
    nop             [31]
    nop             [31]
    nop             [31]
    nop             [31]
    nop             [15]
wgap:
    nop             [31]    ; word: 32 + 32 + 64 = + 128 ticks
    nop             [31]
lgap:
    nop             [1]     ;                        2
.wrap
