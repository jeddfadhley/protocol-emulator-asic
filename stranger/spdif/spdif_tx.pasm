; S/PDIF (IEC 60958) transmitter: biphase-mark coding, B/M/W preambles and
; the even-parity bit, all generated here.
;
; One cell (half a bit time, "UI") = 16 ticks.  A subframe = 64 cells = 1024 ticks.
; Host feeds 27-bit records per subframe, LSB first, packed back to back
; into 16-bit FIFO words (autopull, threshold 16, OUT_RIGHT):
;   bits 0-23 audio (aux nibble first), 24 V, 25 U, 26 C.
;
; Registers:
;   X    current data bit / scratch / preamble mask
;   Y    loop counter
;   ISR  current line level (0 or 0xFFFF); pin = ISR bit 0
;   OSR  data (autopull)
;   CRC  V: running parity (CRCPOLY = 0x8000, fed by every `out x, 1`)
;        H: subframe counter of the 192-frame block (via `mov crc, crc swap`),
;           counts 383..0 down; 0 -> preamble B, odd -> W, even -> M.
;
; Times in the comments are ticks from the preamble's first edge (E0 = 0).

.program spdif_tx
.wrap_target
pre:
    mov isr, ~isr                ; -1
    mov pins, isr                ;  0  edge: cell 0 of the preamble
    mov crc, crc swap            ;  1  V = counter c, H = old parity
    mov x, crc                   ;  2  x = c
    jmp !x, isB                  ;  3
    set y, 25                    ;  4  M: toggles in cells 3,6,7 (mask bits 0,3,4)
    skip !xodd                   ;  5
    set y, 13                    ;  6  W (c odd): cells 3,5,6 (bits 0,2,3)
    jmp x--, store       [3]     ;  7  x = c - 1 (c != 0: always jumps)
isB:
    set y, 7                     ;  4  B: cells 3,4,5 (bits 0,1,2)
    set x, 24                    ;  5
    mov x, x + x                 ;  6  48
    mov x, x + x                 ;  7  96
    mov x, x + x                 ;  8  192
    mov x, x + x                 ;  9  384
    jmp x--, store               ; 10  x = 383
store:
    mov crc, x                   ; 11  V = next counter
    mov crc, crc swap            ; 12  H = next counter
    mov crc, null                ; 13  V = 0: parity starts afresh
    mov x, ::y                   ; 14  mask, cell 3 at bit 15
    set y, 4             [30]    ; 15..45  five cells: 3..7
tail:
    skip !xneg                   ; 46 + 16k
    mov isr, ~isr                ; 47 + 16k
    mov pins, isr        [11]    ; 48 + 16k  edge if this cell's mask bit is 1
    mov x, x + x                 ; 60 + 16k  next mask bit
    jmp y--, tail                ; 61 + 16k
    set y, 26                    ; 126  27 data bits
bitloop:
    mov isr, ~isr                ; S - 1
    mov pins, isr        [12]    ; S       edge: start of bit
    out x, 1                     ; S + 13  (feeds the parity)
    skip !xodd                   ; S + 14
    mov isr, ~isr                ; S + 15
    mov pins, isr        [13]    ; S + 16  mid-bit edge for a 1
    jmp y--, bitloop             ; S + 30
    mov isr, ~isr                ; 991
    mov pins, isr        [12]    ; 992     parity bit: start edge
    mov x, crc                   ; 1005    bit 15 = parity of the 27 bits
    skip !xneg                   ; 1006
    mov isr, ~isr                ; 1007
    mov pins, isr        [14]    ; 1008    mid-bit edge if parity is 1
.wrap                            ; 1023: next preamble's first instruction
