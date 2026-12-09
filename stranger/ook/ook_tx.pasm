.program ook_tx
; OOK transmitter, Manchester coded (bit = level of its first half:
; 1 = high then low, 0 = low then high), as sigrok's "ook" decoder reads it
; with decodeas=Manchester, preamble=1010.
;
; Half bit H = 8 ticks, bit T = 16 ticks.
; Config: out_base = set_base = TX pin, out_count = 1, set_count = 1,
;         autopull, pull_thresh = 16, MSB first (out_right = 0).
; The line idles low (PIN_OUT resets to 0).
;
; Host, per frame: one header word = number of data bits - 1 (0..65535),
; then the data bits MSB first, 16 per word (last word padded).
;
; Frame on the wire:
;   preamble 0 1 0 1 0 1 0 1 (bit 0's low first half is the idle line)
;   data bits
;   stop bit 1 (its low half runs into the idle line)
;   >= 8 T of idle low (the decoder ends a frame after 5 T without edges)
.wrap_target
    pull block                  ; header word (also drops leftover bits)
    out x, 16                   ; X = data bits - 1
    set y, 2                    ; three preamble pairs in the loop
pre:
    set pins, 1         [15]    ; 2H high: end of a 0, start of a 1
    set pins, 0         [14]    ; 2H low (15 + jmp 1)
    jmp y--, pre
    set pins, 1         [15]    ; 2H high: bit 6 second half, bit 7 first half
    set pins, 0         [6]     ; H low: bit 7 second half (7 + out 1)
bit:
    out y, 1                    ; autopull refills the OSR every 16 bits
    mov pins, y         [7]     ; first half = the bit: 8 ticks
    mov pins, ~y        [5]     ; second half: 6 + jmp 1 + out/set 1 = 8
    jmp x--, bit
    set pins, 1         [7]     ; stop bit 1: high half
    set pins, 0                 ; low half and idle gap
    set y, 7
gap:
    jmp y--, gap        [15]    ; 8 x 16 ticks of idle
.wrap
