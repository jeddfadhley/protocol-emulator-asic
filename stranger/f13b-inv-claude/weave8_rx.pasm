; WEAVE-8 receiver for Chronium, engine 0, CLKDIV 0 (one tick per clock).
;
; Config (handin.py): IN_BASE = 9, so `in pins, 1` reads DAT (ui_in[1], pin 9)
; and `pin 15` is CLK (pin (9 + 15) mod 16 = 8 = ui_in[0]). SHIFT = 0 (no
; autopush, MSB-first IN and OUT, no CRC feed: CRC V/H are plain storage).
; TIMEOUT = TMO (handin.py), TRAP = `trap`. This engine owns the MAC, and
; its RX DMA channel moves every pushed word into packet RAM.
;
; Packet RAM: 0..255     decode table: T[c] = nibble, or 0x8000 if c is
;                        uncorrectable (built by this program at start)
;             256..      output words (RX DMA, written by the host's setup)
;             992..1023  one accumulator per data codeword m, at Y0 - m
;                        (Y0 = 1023); each starts at 0x80 (a sentinel bit)
;                        and gets bit j shifted in at round j, so after the
;                        8th bit it is 0x8000 | codeword (bit 15 = complete).
; Registers in the receiver: Y = address of the current codeword slot,
; CRC V = stop address Y0 - 2N, CRC H = Y0, OSR = high-nibble result held
; between its edge and the low nibble's edge.
; Flags: 0 = uncorrectable data codeword in this frame, 1 = checking the gap
; after a frame, 2 = resynchronising after an error.
;
; Output words per frame: header word N-1 (0..15), then N words, one per
; byte (0..255), then a trailer 0x8000 (frame good) or 0xC000 (error).
; A header word 0xC000 means an uncorrectable header (frame lost).
;
.trap trap
; ---------------------------------------------------------------- page 0
entry:
    ljmp start                  ; 0,1: table build and init (page 2)
frame:
    clr flag, 0                 ; (X = 3 and ISR clear or 0x80 on entry)
    wait 1 pin 15               ; first CLK edge of a frame (no timeout)
    jmp h_in
h_loop:
    wait 1 pin 15 timeout
h_in:
    in pins, 1
    wait 0 pin 15 timeout
    in pins, 1
    jmp x--, h_loop
    ; ISR = header codeword
    mput mac.rd, isr            ; T[c]
    mget x, mac.rdq
    skip !xneg
    jmp hdr_bad
    mov isr, x
    push                        ; header word: N-1
    mov x, x + x                ; 2(N-1)
    mov x, ~x                   ; -2N+1
    mov crc, crc swap           ; V = Y0
    mov y, crc                  ; Y = Y0: first codeword slot
    mov crc, crc swap
    mov x, x + y                ; Y0 - 2N + 1
    jmp x--, h2                 ; Y0 - 2N
h2:
    mov crc, x                  ; V = stop
rise:                           ; even codeword m (rising CLK edge)
    wait 1 pin 15 timeout
    mput mac.rd, y
    mget isr, mac.rdq
    in pins, 1                  ; DAT at this edge
    mov x, isr
    skip !xneg
    jmp r_done                  ; 8th bit: complete
    mput mac.pw, y
    mput mac.wr, isr
    jmp y--, fall
fall:                           ; odd codeword m (falling CLK edge)
    wait 0 pin 15 timeout
    mput mac.rd, y
    mget isr, mac.rdq
    in pins, 1
    mov x, isr
    skip xneg
    jmp f_norm
    ljmp f_done                 ; 8th bit: complete (page 1)
f_norm:
    mput mac.pw, y
    mput mac.wr, isr
    jmp y--, f2
f2:
    mov x, crc
    jmp x!=y, rise
    mov crc, crc swap           ; end of a round: Y = Y0
    mov y, crc
    mov crc, crc swap
    jmp rise
r_done:                         ; high nibble of a byte
    mput mac.rd, x              ; T[c] (address = low 10 bits = c)
    mget x, mac.rdq
    skip !xneg
    set flag, 0
    mov osr, x                  ; keep it for the low nibble
    set x, 1                    ; slot back to the sentinel 0x80
    mov isr, x
    in null, 7
    mput mac.pw, y
    mput mac.wr, isr
    jmp y--, fall
hdr_bad:
    ljmp hdr_bad2
; ---------------------------------------------------------------- page 1
f_done:                         ; low nibble: byte = 16 * hi + lo
    mput mac.rd, x
    mget x, mac.rdq
    skip !xneg
    set flag, 0
    mov isr, osr
    in x, 4
    push
    set x, 1
    mov isr, x
    in null, 7
    mput mac.pw, y
    mput mac.wr, isr
    jmp y--, f3
f3:
    mov x, crc
    ljmp x!=y, rise
    ; all 8 + 16N edges received: the next CLK edge must be a gap away
    set flag, 1        [20]
    nop                [20]
    wait 1 pin 15 timeout       ; a trap here is the good outcome
    clr flag, 1                 ; an edge came too soon
    set x, 3
    mov isr, ::x
    push                        ; trailer: error
    jmp resync
trap:
    skip !flag 1
    jmp gap_ok
    skip !flag 2
    jmp rs_ok
    set x, 3                    ; a CLK edge missing inside a frame
    mov isr, ::x
    push                        ; trailer: error
    jmp reinit
gap_ok:
    clr flag, 1
    set x, 1
    skip !flag 0
    set x, 3
    mov isr, ::x
    push                        ; trailer: 0x8000 good, 0xC000 error
    set x, 3
    ljmp frame
hdr_bad2:
    set x, 3
    mov isr, ::x
    push                        ; header word 0xC000: frame lost
resync:                         ; skip CLK edges until a gap
    set flag, 2
rs_loop:
    wait 0 pin 15 timeout
    wait 1 pin 15 timeout
    jmp rs_loop
rs_ok:
    clr flag, 2
reinit:                         ; every slot back to the sentinel 0x80
    set x, 31
    mov isr, x
    in null, 5                  ; 992
    mput mac.pw, isr
    set x, 1
    mov isr, x
    in null, 7                  ; 0x80
    set x, 31
ri_loop:
    mput mac.wr, isr
    jmp x--, ri_loop
    set x, 3
    ljmp frame
; ---------------------------------------------------------------- page 2
; The decode table T, built by the engine itself before it receives: for
; c = 255 down to 0 the syndrome S = s3 s2 s1 s0 of codeword c (TASK.md),
; then `page 3` + `mov pc, x` into the 16-entry jump table jt (page 3,
; words 0-15), whose handlers put T[c] in X.
b_loop:
    ; mov osr, ::crc puts c bit-reversed in the top byte, so OUT (MSB
    ; first) gives p0 p1 p2 p3 n0 n1 n2 n3
    mov isr, null
    ; s3 = n3 + n2 + n1 + p3 (mod 2)
    mov osr, ::crc
    out null, 3
    out x, 1                    ; p3
    out null, 1
    out y, 1                    ; n1
    mov x, x + y
    out y, 1                    ; n2
    mov x, x + y
    out y, 1                    ; n3
    mov x, x + y
    in x, 1
    ; s2 = n3 + n2 + n0 + p2
    mov osr, ::crc
    out null, 2
    out x, 1                    ; p2
    out null, 1
    out y, 1                    ; n0
    mov x, x + y
    out null, 1
    out y, 1                    ; n2
    mov x, x + y
    out y, 1                    ; n3
    mov x, x + y
    in x, 1
    ; s1 = n3 + n1 + n0 + p1
    mov osr, ::crc
    out null, 1
    out x, 1                    ; p1
    out null, 2
    out y, 1                    ; n0
    mov x, x + y
    out y, 1                    ; n1
    mov x, x + y
    out null, 1
    out y, 1                    ; n3
    mov x, x + y
    in x, 1
    ; s0 = n2 + n1 + n0 + p0
    mov osr, ::crc
    out x, 1                    ; p0
    out null, 3
    out y, 1                    ; n0
    mov x, x + y
    out y, 1                    ; n1
    mov x, x + y
    out y, 1                    ; n2
    mov x, x + y
    in x, 1
    mov x, isr                  ; S
    mov isr, null
    page 3
    mov pc, x                   ; to jt + S
    nop                         ; padding to a page start
    nop                         ; padding to a page start
    nop                         ; padding to a page start
    nop                         ; padding to a page start
    nop                         ; padding to a page start
    nop                         ; padding to a page start
    nop                         ; padding to a page start
    nop                         ; padding to a page start
    nop                         ; padding to a page start
    nop                         ; padding to a page start
    nop                         ; padding to a page start
    nop                         ; padding to a page start
    nop                         ; padding to a page start
    nop                         ; padding to a page start
    nop                         ; padding to a page start
; ---------------------------------------------------------------- page 3
jt:
    jmp b_ok        ; 0000
    jmp b_ok        ; 0001
    jmp b_ok        ; 0010
    jmp b_err       ; 0011
    jmp b_ok        ; 0100
    jmp b_err       ; 0101
    jmp b_err       ; 0110
    jmp b_f0        ; 0111 flip n0
    jmp b_ok        ; 1000
    jmp b_err       ; 1001
    jmp b_err       ; 1010
    jmp b_f1        ; 1011 flip n1
    jmp b_err       ; 1100
    jmp b_f2        ; 1101 flip n2
    jmp b_f3        ; 1110 flip n3
    jmp b_err       ; 1111
b_ok:                           ; n = c >> 4 (ISR is clear here)
    mov osr, crc
    out null, 8
    out x, 4
    in x, 4
    jmp b_fx
b_err:
    set x, 1
    mov isr, ::x                ; 0x8000
    jmp b_fx
b_f3:
    mov osr, crc
    out null, 8
    out x, 1
    mov x, ~x
    in x, 1
    out x, 3
    in x, 3
    jmp b_fx
b_f2:
    mov osr, crc
    out null, 8
    out x, 1
    in x, 1
    out x, 1
    mov x, ~x
    in x, 1
    out x, 2
    in x, 2
    jmp b_fx
b_f1:
    mov osr, crc
    out null, 8
    out x, 2
    in x, 2
    out x, 1
    mov x, ~x
    in x, 1
    out x, 1
    in x, 1
    jmp b_fx
b_f0:
    mov osr, crc
    out null, 8
    out x, 3
    in x, 3
    out x, 1
    mov x, ~x
    in x, 1
b_fx:
    mov x, isr                  ; T[c]; runs on into page 4
    nop                         ; padding to a page start
    nop                         ; padding to a page start
    nop                         ; padding to a page start
    nop                         ; padding to a page start
; ---------------------------------------------------------------- page 4
b_wr:
    mov y, crc                  ; c
    mput mac.pw, y
    mput mac.wr, x              ; T[c]
    jmp y--, b_next
    jmp b_done
b_next:
    mov crc, y
    ljmp b_loop
b_done:
    set x, 31                   ; CRC H = Y0 = 1023
    mov isr, x
    in x, 5
    mov crc, isr
    mov crc, crc swap
    ljmp reinit
start:                          ; program entry (from word 0)
    clr flag, 0
    clr flag, 1
    clr flag, 2
    set x, 31
    mov isr, x
    in x, 3                     ; 255
    mov crc, isr                ; V = c
    ljmp b_loop
