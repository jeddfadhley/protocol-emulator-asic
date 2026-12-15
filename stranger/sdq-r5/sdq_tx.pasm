; SDQ host transmitter (bus master writes), engine 0, CLKDIV 0 (1 tick = 1 clock = 20 ns)
; Pin: uio 0, open drain. PIN_OUT[0] = 0; the program drives PIN_OE[0]:
;   set pindirs 1 = pull the line low, set pindirs 0 = release (pull-up -> high).
; Config: SET_BASE = OUT_BASE = 0, SET_COUNT = OUT_COUNT = 1, OUT_RIGHT (LSB first),
;         PULL_THRESH = 8 (the OSR count counts the 8 bits of a byte), no autopull.
; Host words per message: n (the byte count), then the n bytes, one per word.
;
; Times (clocks after the falling edge of each pulse):
;   Break:  low 753 (15.06 us), then high 252 (5.04 us) before the first bit.
;   Bit slot 508 clocks (10.16 us): low 100 (2 us) for a 1, low 350 (7 us) for a 0.
;   Back-to-back slots are exactly 508 clocks, also across bytes, while the
;   TX FIFO has data; if it is empty the line just stays high longer.

.wrap_target
msg:
    pull block                  ; header: number of bytes n (1-24)
    out y, 16                   ; Y = n
    jmp y--, brk                ; Y = n - 1 (n >= 1, so it falls to brk either way)
brk:
    set pindirs, 1              ; t = 0: Break, line low
    set x, 24           [1]     ; t = 1, 2
bl: jmp x--, bl         [29]    ; t = 3 .. 752 (25 x 30)
    set pindirs, 0              ; t = 753: release (tB = 753 clocks)
    set x, 7                    ; t = 754
br: jmp x--, br         [30]    ; t = 755 .. 1002 (8 x 31)
byte:
    pull block                  ; t = 1003: next data byte (bits 7:0)
    mov osr, ~osr               ; t = 1004: invert, so pindir = NOT bit; OSR count = 0
bit:
    set pindirs, 1              ; t = 0: falling edge of the slot
    set x, 2            [2]     ; t = 1 .. 3
l1: jmp x--, l1         [31]    ; t = 4 .. 99 (3 x 32)
    out pindirs, 1              ; t = 100: a 1 releases here (low 100 = 2 us)
    set x, 7                    ; t = 101
l2: jmp x--, l2         [30]    ; t = 102 .. 349 (8 x 31)
    set pindirs, 0              ; t = 350: a 0 releases here (low 350 = 7 us)
    set x, 4            [2]     ; t = 351 .. 353
l3: jmp x--, l3         [29]    ; t = 354 .. 503 (5 x 30)
    jmp !osre, cont             ; t = 504: OSR count < 8: more bits
    jmp y--, byte               ; t = 505: more bytes -> pull 506, mov 507, edge 508
.wrap                           ; message done: back to msg for the next header
cont:                          ; more bits in this byte (from t = 504)
    nop                 [1]     ; t = 505, 506
    jmp bit                     ; t = 507 -> next slot at 508
