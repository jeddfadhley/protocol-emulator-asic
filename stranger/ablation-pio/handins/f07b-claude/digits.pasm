; SEESAW receiver, engine 1: toggle counts -> digits -> bytes, framing.
; In: STROBE = pin 0 (jmp_pin), CRCOK = pin 4 (in_base).
; Out: pins 1-2 = digit, pin 3 = VALID (out_base 1, out_count 3); flag 0 = "take it".
; RX FIFO: 0x100 | byte for T, each data byte and C;
;          then 0x300 (frame good) or 0x200 (bad check), at the silence.
;          A frame that is not a whole number of bytes ends in another value.
; ISR: a 1 as sentinel, then the bits of the byte; autopush at 9 bits.
; OSR: only its bit count is used, 4 per digit: 16 = byte complete.
; Y = 3 - (toggles so far - 1).  X = silence timer.
.program seesaw_digits
start:
    set y, 3
    in y, 1                 ; sentinel
    in null, 4              ; T is a byte 0000tttt
    mov osr, null
    out null, 8             ; so only 2 digits are missing
    wait 1 gpio 0           ; first edge of a frame
.wrap_target
next:
    wait 0 gpio 0
    set x, 31
timer:
    jmp pin, event
    jmp x--, timer   [4]    ; 32 x 6 = 192 clocks without an edge
    jmp done                ; cut-off frame
event:
    nop              [6]    ; past the end of a short pulse
    jmp pin, other
    jmp y--, next           ; same wire: count it; the 5th toggle falls through
tail:                       ; end bursts: nothing more until the silence
    wait 0 gpio 0
    set x, 31
quiet:
    jmp pin, tail
    jmp x--, quiet   [4]
done:
    mov pins, null   [3]    ; VALID = 0: end of frame, for engine 2
    set flag, 0      [31]   ; engine 2 answers on CRCOK
    in pins, 1              ; at most 8 bits so far: no push yet
    in null, 8              ; pushed, whatever was in ISR: 1, CRCOK, 8 zeros
    jmp start
other:                      ; the burst before this edge was digit 3 - Y
    mov x, ~y
    mov pins, x             ; bit 2 of ~Y is 1: VALID
    set y, 3
    set flag, 0
    in x, 2                 ; the 4th digit pushes the byte
    out null, 4
    jmp !osre, next
    in y, 1                 ; sentinel of the next byte
    mov osr, null
.wrap
