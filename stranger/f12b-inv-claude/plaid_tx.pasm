; PLAID sender, engine 0, CLKDIV 0 (1 tick = 1 clock = 1 sample of 20 ns).
; CLK (wire 0) = side-set pin 0.  DAT (wire 1) = OUT/SET pin 1.
; Host config: SIDE_BASE 0, OUT_BASE 1, SET_BASE 1, SET_COUNT 1,
;   SHIFT: CRC_OUT, shift left, PULL_THRESH 16; CRCPOLY 0x8000 (1-bit parity
;   in CRC[15]); MAC owned by engine 0 and enabled.
; Host pushes per message: C, then the C channel values (0..4095).
;
; Storage: channel j at packet-RAM word C-1-j, as s = (v << 4) | (p << 3),
; p = XOR of v's 12 bits. Each row the word is read, its bit 15 is the next
; slot value, and 2*s is written back; after 12 rows bit 15 is p (row 12).
;
; Slot timing (ticks from a DAT change "emit" at 0): CLK rises 25, falls 75,
; next emit 100. While CLK is high (25..75) a "prep" routine loads OSR with
; the NEXT slot's value (in bit 15) and X with the next prep routine's
; address; emit does `out pins, 1` (also feeding the parity CRC) and
; `mov pc, x`. Every prep routine takes exactly 50 ticks (ladder below).

.side_set 1
.define E_D   1          ; addresses of the prep routines (checked by handin.py)
.define E_P   13
.define E_R   16
.define E_END 27

    jmp load            side 0          ; 0: restart entry

; ---- D: next slot is a data slot at RAM address Y (50 ticks) ----
D:  nop                 side 1 [7]      ; R enters Dbody 8 ticks after its own start
Dbody:
    mput mac.rd, y      side 1 [3]
    mget x, mac.rdq     side 1          ; x = s
    mov osr, x          side 1          ; next slot value = s[15]
    mov x, x + x        side 1
    mput mac.pw, y      side 1
    mput mac.wr, x      side 1          ; write back 2*s
    set x, E_D          side 1
    jmp !y, Dlast       side 1
    jmp y--, Dcont      side 1          ; y != 0 here: always jumps
Dlast:
    set x, E_P          side 1          ; last channel of the row: parity next
Dcont:
    jmp pad1            side 1 [13]

; ---- P: next slot is the row parity (odd): ~XOR of the row ----
P:  mov osr, ~crc       side 1
    set x, E_R          side 1
    jmp pad2            side 1 [15]

; ---- R: a parity slot is on the wire; start the next row or end ----
R:  mov crc, crc swap   side 1          ; V = rows left, H = junk
    mov x, crc          side 1
    jmp x--, Rmore      side 1
    mov osr, null       side 1          ; done: DAT returns to 0 at the next emit
    set x, E_END        side 1
    jmp pad2            side 1 [12]
Rmore:
    mov crc, x          side 1
    mov crc, crc swap   side 1          ; H = rows left
    mov crc, null       side 1          ; V = 0: row parity accumulator
    mov y, isr          side 1          ; y = C-1
    jmp Dbody           side 1

; ---- END: after the frame, CLK low, DAT 0; wait > 1000 ticks (GAP) ----
END:
    set x, 1            side 0
Eo: set y, 31           side 0
Ei: jmp y--, Ei         side 0 [15]
    jmp x--, Eo         side 0

; ---- load a message: C, then C values ----
load:
    pull block          side 0
    out y, 16           side 0          ; y = C
    jmp y--, L1         side 0          ; y = C-1 (C >= 1)
L1: mov isr, y          side 0
Lch:
    pull block          side 0          ; OSR = v
    mov x, osr          side 0
    mov crc, null       side 0
Lp: out null, 1         side 0          ; 16 bits through the parity CRC
    jmp !osre, Lp       side 0
    mov osr, ::crc      side 0          ; osr = p
    mov x, x + x        side 0
    mov x, x + osr      side 0          ; (v << 1) | p
    mov x, x + x        side 0
    mov x, x + x        side 0
    mov x, x + x        side 0          ; (v << 4) | (p << 3)
    mput mac.pw, y      side 0
    mput mac.wr, x      side 0
    jmp y--, Lch        side 0

; ---- frame start: DAT 1, 25 ticks later the SYNC pulse (150 high) ----
    set pins, 1         side 0 [15]     ; t = -25
    set x, 12           side 0          ; rows after row 0
    mov crc, x          side 0
    mov crc, crc swap   side 0
    mov crc, null       side 0
    mov y, isr          side 0 [4]
    set x, 5            side 1 [2]      ; t = 0: SYNC rises
Sw: jmp x--, Sw         side 1 [15]     ; 6 x 16
    jmp D               side 1          ; t = 99; D runs 100..149

; ---- padding ladder, fall, emit ----
pad2:
    nop                 side 1 [15]     ; t = 18 (from rise)
pad1:
    nop                 side 1 [15]     ; t = 34
fall:
    nop                 side 0 [15]     ; t = 50: CLK falls
    nop                 side 0 [8]
emit:
    out pins, 1         side 0 [15]     ; 25 after the fall: DAT = next value
    mov pc, x           side 0 [8]      ; 25 later: rise (prep) or END
