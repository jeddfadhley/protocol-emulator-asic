; TALLY receiver, engine 1: framing, bytes, length; words to the host.
; IN_BASE = 0 (B), JMP_PIN = 2 (M), IN shifts left, PULL_THRESH = 8, CLKDIV 0.
; Words: 0x0001 message starts; 0x0100 | byte; 0x0008 message ended and is
; valid (check byte, padding, symbol count, 2 <= K <= 16). An invalid message
; gets no 0x0008. Never 0, so 0 from the port means "empty".
.program tally_bytes
.wrap_target
hunt:
    wait 1 gpio 7
h1:
    jmp pin, h2             ; a marker event
    jmp hunt
h2:
    mov isr, null
    in pins, 1
    mov x, isr
    jmp !x, hunt            ; M,B = 1,1 is the start marker's last event
    push                    ; 0x0001 (X stays 1)
    set y, 16               ; at most 16 bytes
byte:
    mov osr, null           ; the OSR count counts 8 bits
    in x, 1                 ; the tag, bit 8 of the word
bit:
    wait 1 gpio 7
    jmp pin, end
    in pins, 1
    out null, 1
    jmp !osre, bit
    push                    ; 0x0100 | byte
    jmp y--, byte
    jmp hunt                ; 17 bytes: invalid
end:
    mov isr, null    [8]    ; engine 2 settles BAD (pin 6) meanwhile
    in pins, 7              ; BAD 0 0 0 M 0 B, good = 0000100
    wait 1 gpio 7
    wait 1 gpio 7
    in pins, 1              ; the marker's d: good = 0
    set x, 15
    jmp x!=y, two
    jmp h1                  ; one byte only: invalid
two:
    mov x, isr
    set y, 8
    jmp x!=y, h1            ; invalid, or a start marker: look again
    push                    ; 0x0008
.wrap
