.program pd_sym
; USB PD framing and 4b5b line code, engine 1. Sends one packet per
; host request:  word 0 = N - 1, then N 16-bit words (header, data
; objects low half first, CRC-32 low half first), each sent LSB first.
; Emits SOP (Sync-1 x3, Sync-2), the 4b5b symbol of every nibble, EOP.
; Symbols go to engine 0 on pins 9..13 (set_base 9, set_count 5) with
; flag 0 as "symbol ready" (engine 0 clears it when it latches the pins).
; Config: out_right, pull_thresh 16 (default). Origin 0: the table must sit
; at 32..63 because "mov pc, x" uses the low 6 bits of 2*~nibble = 62 - 2n.
.wrap_target
start:
    pull block
    out y, 16                   ; Y = words - 1
    set flag, 1                  ; engine 0: send the preamble
    set x, 2
sop:
    wait 0 flag 0               ; previous symbol latched
    set pins, 0x18              ; Sync-1
    set flag, 0
    jmp x--, sop
    wait 0 flag 0
    set pins, 0x11              ; Sync-2
    set flag, 0
word:
    pull block
nib:
    wait 0 flag 0
    out x, 4                    ; next nibble, low first
    mov x, ~x
    mov x, x + x                ; low 6 bits = 62 - 2n
    mov pc, x                   ; -> table entry for n
posted:
    set flag, 0
    jmp !osre, nib              ; 4 nibbles per word
    jmp y--, word
    wait 0 flag 0
    set pins, 0x0D              ; EOP
    set flag, 0
    wait 0 flag 0               ; EOP latched by engine 0
    set flag, 2                  ; engine 0: end the packet after it
.wrap
    nop                         ; padding up to the table at 32
    nop                         ; padding up to the table at 32
    nop                         ; padding up to the table at 32
    nop                         ; padding up to the table at 32
    nop                         ; padding up to the table at 32
    nop                         ; padding up to the table at 32
    nop                         ; padding up to the table at 32
; 4b5b table: entry for nibble n at 62 - 2n
    set pins, 0x1D              ; F
    jmp posted
    set pins, 0x1C              ; E
    jmp posted
    set pins, 0x1B              ; D
    jmp posted
    set pins, 0x1A              ; C
    jmp posted
    set pins, 0x17              ; B
    jmp posted
    set pins, 0x16              ; A
    jmp posted
    set pins, 0x13              ; 9
    jmp posted
    set pins, 0x12              ; 8
    jmp posted
    set pins, 0x0F              ; 7
    jmp posted
    set pins, 0x0E              ; 6
    jmp posted
    set pins, 0x0B              ; 5
    jmp posted
    set pins, 0x0A              ; 4
    jmp posted
    set pins, 0x15              ; 3
    jmp posted
    set pins, 0x14              ; 2
    jmp posted
    set pins, 0x09              ; 1
    jmp posted
    set pins, 0x1E              ; 0
    jmp posted
