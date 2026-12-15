.program t55xx_sequencer
; Engine 1, CLKDIV 0. Builds one T55xx downlink command per header word and
; times it in carrier periods (FC), counted with flag 1 from the carrier
; engine. It drives no pin itself: it sets flag 0 for a gap.
;
; Flags: 0 gap (to the carrier), 1 period tick (from the carrier),
;        2 password given, 3 write or read, 4 write, 5 reset.
;
; Host words (one TX FIFO word per field, right-aligned):
;   header: [3] cmd is write, [2] cmd is read, [1] cmd is reset,
;           [0] a password is given (wake: always)
;   then, as the command has them: p, P[31:16], P[15:0], L, D[31:16], D[15:0], A
;
; Timing (period counts N; on the pin a run of N field periods is N - 0.5 FC
; edge to edge, a run of N missing periods is a gap of N + 0.5 FC):
;   start gap 20 (20.5 FC), write gap 12 (12.5 FC),
;   bit 0: 24 periods on (23.5 FC), bit 1: 56 periods on (55.5 FC),
;   field on after a command (counted from its last gap) before the next
;   start gap: write 800, reset 320, read/wake 96, power-up 256 periods.
;
; Calls: Y = return trampoline (an address below 32), "ljmp emit";
; emit returns with "mov pc, y", the trampoline jumps on.
.define T1 1
.define T2 3
.define T3 5
.define T4 7
.define T5 9
.define T6 11
.define T7 13
.define T8 15

    jmp boot                ; word 0: entry after restart
t1: ljmp r1
t2: ljmp r2
t3: ljmp r3
t4: ljmp r4
t5: ljmp r5
t6: ljmp r6
t7: ljmp r7
t8: ljmp post

; emit: send the bits left in OSR (MSB first) until the OSR is empty.
; Entered right after a period tick, with flag 0 set (in a gap); leaves the
; same way, at the end of the write gap after the last bit.
emit:
    out x, 1
    clr flag, 0              ; field on from the next period
    jmp !x, e_zero
    set x, 31               ; bit 1: 32 extra periods
e_one:
    wait 1 flag 1
    jmp x--, e_one
e_zero:
    set x, 23               ; 24 periods
e_on:
    wait 1 flag 1
    jmp x--, e_on
    set flag, 0              ; write gap from the next period
    set x, 11               ; 12 periods
e_gap:
    wait 1 flag 1
    jmp x--, e_gap
    jmp !osre, emit
    mov pc, y

boot:
    clr flag, 0
    set x, 7                ; power-up: 8 x 32 = 256 periods of field
    jmp hold

; after the last bit's gap: field on, then hold long enough for this command
post:
    clr flag, 0              ; field on from the next period
    set x, 2                ; read / wake: 3 x 32 = 96 periods
    skip !flag 4
    set x, 24               ; write: 25 x 32 = 800 periods
    skip !flag 5
    set x, 9                ; reset: 10 x 32 = 320 periods
hold:
    set y, 31
hold_in:
    wait 1 flag 1
    jmp y--, hold_in
    jmp x--, hold

main:
    pull block              ; header (field stays on while we wait)
    out null, 12
    clr flag, 3
    out x, 1                ; write?
    clr flag, 4
    skip !xodd
    set flag, 4
    skip !xodd
    set flag, 3
    out x, 1                ; read?
    skip !xodd
    set flag, 3
    out x, 1                ; reset?
    clr flag, 5
    skip !xodd
    set flag, 5
    out x, 1                ; password given?
    clr flag, 2
    skip !xodd
    set flag, 2
    ; start gap, synchronised to a fresh period tick
    clr flag, 1
    wait 1 flag 1
    set flag, 0
    set x, 19               ; 20 periods
sgap:
    wait 1 flag 1
    jmp x--, sgap
    ; command bit 1: '1', or '0' for reset
    mov osr, ~null
    skip !flag 5
    mov osr, null
    out null, 15
    set y, T1
    ljmp emit
r1: ; command bit 2: p (write, read) or '0' (wake, reset)
    mov osr, null
    skip !flag 3
    pull block
    out null, 15
    set y, T2
    ljmp emit
r2: ; password, 32 bits, if given
    skip flag 2
    jmp r4
    pull block
    set y, T3
    ljmp emit
r3:
    pull block
    set y, T4
    ljmp emit
r4: ; wake and reset end here
    skip flag 3
    jmp to_post
    mov osr, null           ; read: '0'
    skip !flag 4
    pull block              ; write: L
    out null, 15
    set y, T5
    ljmp emit
r5: ; data, 32 bits, write only
    skip flag 4
    jmp r7
    pull block
    set y, T6
    ljmp emit
r6:
    pull block
    set y, T7
    ljmp emit
r7: ; block address, 3 bits
    pull block
    out null, 13
    set y, T8
    ljmp emit
to_post:
    ljmp post
