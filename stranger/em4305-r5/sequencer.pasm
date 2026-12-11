.program em4305_seq
; Engine 1 (CLKDIV 0): the EM4305 reader-to-tag command sequencer.
; It never drives a pin. It decides, once per RF period, whether engine 0's
; next period is field on or off (flag 1), counting periods on flag 0.
;
; Flags: 0 period tick (from engine 0)   1 field off (to engine 0)
;        2 running even parity            3 bit being sent is 1
;        4 idle, ready for a message (to the host)
;        5 command is Write Word          6 second data word pulled
; Config: OUT_RIGHT (LSB first), PULL_THRESH 16, no autopull, CRC_OUT with
; CRCPOLY 0x0100 (x^8 + 1): every `out y, 1` folds its bit into the CRC, so
; after the 32 data bits CRC[15-j] = Pj, the column parity.
; Host words, TX FIFO: header = cmd | addr << 2 (cmd 0 login, 1 write,
; 2 protect), then data[15:0], then data[31:16].
;
; Subroutine SB (page 1) sends one bit (32 RF periods). It is entered right
; after a period tick and returns (page 0 + mov pc, isr) right after one.
; ISR = the return address in page 0, set by the caller with
; `set y, R` + `mov isr, y`. handin.py checks every R_* against its label.
;
; Timing rule: from a period tick to the next `clr/set flag, 1` there must
; be fewer than ~190 clocks (engine 0 reads flag 1 200 clocks after it
; raises flag 0); here it is at most about 12 instructions.

.define R_HRET  6
.define R_DATA  13
.define R_RRET  21
.define R_PRET  26
.define R_CRET  24      ; cret = 39 = 63 - 24: set with mov isr, ~y

; ---- page 0: the call sites (every return address is here) ----
    ljmp start                  ; restart entry
hbit:                           ; header (and address) bits from the OSR
    set y, R_HRET
    mov isr, y
    ljmp sbo
hret:
    jmp x--, hbit
    set y, R_DATA
    mov isr, y
    skip flag 5                 ; (skip cannot cancel a two-word ljmp)
    jmp data                    ; not a write: no address parity
    ljmp sbp                    ; write: even parity of A0..A3 0 0
data:
    mov crc, null               ; column parity starts here
    clr flag, 6
    pull block                  ; D0..D15
row:
    set x, 7
rbit:
    set y, R_RRET
    mov isr, y
    ljmp sbo
rret:
    jmp x--, rbit
    set y, R_PRET
    mov isr, y
    ljmp sbp                    ; row parity
pret:
    jmp !osre, row              ; second row of this word
    skip flag 6
    jmp word2
    jmp cols
word2:
    set flag, 6
    pull block                  ; D16..D31
    jmp row
cols:
    mov osr, ::crc              ; OSR[j] = Pj, OSR[8..15] = 0
    set x, 8                    ; P0..P7, then the stop bit 0
cbit:
    set y, R_CRET
    mov isr, ~y
    ljmp sbo
cret:
    jmp x--, cbit
.wrap                           ; on to start (page 1); wrap costs nothing
    nop                         ; padding: page 1 starts at word 64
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

; ---- page 1 ----
.wrap_target
start:                          ; field on, at least 400 RF periods
    clr flag, 1
    set x, 24                   ; 25 x 16 = 400 periods, + >= 1 at the FFS resync
st_o:
    set y, 15
st_w:
    wait 1 flag 0
    jmp y--, st_w
    jmp x--, st_o
    set flag, 4                 ; idle: the host may send
    pull block                  ; header (the field keeps running meanwhile)
    clr flag, 4
    clr flag, 5
    out x, 2                    ; command index
    set y, 24                   ; login:   0, C0 C1 C2 P = 0 0 1 1  (LSB first)
    jmp !x, hdr5
    jmp x--, h1                 ; always jumps (X = 1 or 2, now 0 or 1)
h1:
    set y, 6                    ; protect: 0, 1 1 0 0
    jmp x--, hdr5               ; X was 1: protect
    set y, 20                   ; write:   0, 0 1 0 1
    set flag, 5
    set x, 10                   ; 11 bits: 0 C0 C1 C2 P A0 A1 A2 A3 0 0
    jmp hdr
hdr5:
    set x, 4                    ; 5 bits: 0 C0 C1 C2 P
hdr:
    mov isr, null
    in osr, 4                   ; address A3..A0
    in y, 5                     ; ISR = addr << 5 | pattern
    mov osr, isr
    clr flag, 2
    clr flag, 0
    wait 1 flag 0               ; a fresh period tick
    set flag, 1                 ; First Field Stop: 55 periods off
    set y, 26                   ; 27 + 28 = 55
ffs1:
    wait 1 flag 0
    jmp y--, ffs1
    set y, 27
ffs2:
    wait 1 flag 0
    jmp y--, ffs2
    ljmp hbit                   ; the first bit (0) starts now

sbp:                            ; send the parity bit (flag 2)
    set y, 0
    skip !flag 2
    set y, 1
    jmp sb
sbo:                            ; send the next OSR bit
    out y, 1
sb:                             ; send the bit in Y
    clr flag, 1                 ; field on for the next 16 periods
    clr flag, 3
    jmp !y, sb_w
    set flag, 3
    skip !flag 2                ; a 1 toggles the parity
    jmp sb_c
    set flag, 2
    jmp sb_w
sb_c:
    clr flag, 2
sb_w:
    set y, 15
sb_w1:
    wait 1 flag 0
    jmp y--, sb_w1
    skip flag 3
    set flag, 1                 ; a 0: field off for the next 16 periods
    set y, 15
sb_w2:
    wait 1 flag 0
    jmp y--, sb_w2
    page 0
    mov pc, isr
