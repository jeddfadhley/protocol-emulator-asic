; OTQ-4 receiver, engine 0: digits -> 12-bit words, parity, count, closing.
;
; IN_BASE 14, OUT left, CRC_OUT, CRCPOLY 0x0001, PUSH_THRESH 12 (no
; autopush), line decoder on (BITINC 0). TIMEOUT ends a message (about 150
; ticks after its last event). RX DMA channel 0 moves the RX FIFO into the
; packet RAM.
;
; Per event (flag 0 from engine 2): sample at T+16; mask by XOR in the CRC
; unit (see check.pasm): V[3:0] = mask (P A2 A1 A0), V[5:4] = 0 (pins 12/13
; are constant). `mov pc, crc` jumps into the parity table at word
; 64 + mask: an even mask (0, 2 or 4 wires) sets flag 3. If the ISR already
; holds 4 digits they are pushed (one word, 512 d0 + 64 d1 + 8 d2 + d3),
; then the new digit is shifted in. So the last 4 digits of a message (3
; check digits and the closing event) are never pushed: at the end of a
; message the ISR is replaced by the marker 0xFFFF, which is pushed.
; Y counts events down from 0.
; End of message (timeout trap): n = events; flag 4 unless n is 8..44 and
; a multiple of 4; flag 5 unless all wires are 0 after the last event.
; Program start: flag 7 if the wires are not 0 (the first sample).
.program otq_words
.trap msg_end
; ---------------- page 0 ----------------
init:
    mov osr, pins           ; first-sample check
    out null, 2
    out x, 4                ; P A2 A1 A0
    jmp !x, init_ok
    set flag, 7
init_ok:
    mov crc, null
    mov isr, null
    set y, 0
    ljmp first
msg_end:
    mov x, ~y               ; n - 1
    set y, 7
    skip x>=y
    set flag, 4             ; n < 8
    set y, 22
    mov y, y + y            ; 44
    skip x<y
    set flag, 4             ; n > 44
    mov osr, ::x
    out y, 2                ; the two low bits of n - 1
    set x, 3
    skip x==y
    set flag, 4             ; n not a multiple of 4
    mov osr, crc            ; levels after the last event
    out null, 2
    out x, 4
    jmp !x, close_ok
    set flag, 5             ; wires not all 0 after the closing event
close_ok:
    mov isr, ~null
    push block              ; end-of-message marker 0xFFFF
    mov crc, null
    set y, 0
    ljmp first
; padding up to word 64 (never executed)
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
; ---------------- page 1 ----------------
table:                      ; word 64 + mask
    jmp bad                 ; 0000
    jmp ok                  ; 0001
    jmp ok                  ; 0010
    jmp bad                 ; 0011
    jmp ok                  ; 0100
    jmp bad                 ; 0101
    jmp bad                 ; 0110
    jmp ok                  ; 0111
    jmp ok                  ; 1000
    jmp bad                 ; 1001
    jmp bad                 ; 1010
    jmp ok                  ; 1011
    jmp bad                 ; 1100
    jmp ok                  ; 1101
    jmp ok                  ; 1110
    jmp bad                 ; 1111
loop:
    wait 1 flag 0 timeout [11]
ev:
    jmp y--, ev2            ; count the event
ev2:
    mov x, pins             ; T+16
    mov osr, x
    out null, 1
    out null, 1
    out null, 1
    out null, 1
    out null, 1
    out null, 1             ; V[3:0] = mask
    mov pc, crc             ; parity table
ok:
    push iffull block       ; 4 digits waiting: one word
    in crc, 3               ; the digit
    mov crc, x              ; V = this snapshot
    jmp loop
bad:
    set flag, 3             ; even number of wires toggled
    jmp ok
first:
    wait 1 flag 0 [10]      ; first event of a message (no timeout)
    jmp ev
