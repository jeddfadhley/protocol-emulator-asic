; cJTAG (IEEE 1149.7) OScan1 probe (DTS) transmitter for Chronium, engine 0.
;
; Pins: side-set pin 8 = TCKC (uo_out[0]); TMSC = pin 0 (uio[0]),
; OUT_BASE = SET_BASE = 0, OUT_COUNT = SET_COUNT = 1, IN_BASE = 0.
; Config: CLKDIV 0 (1 tick = 20 ns), OUT_RIGHT, AUTOPULL, PULL_THRESH 16.
;
; Every TCKC cycle is 5 ticks low + 5 ticks high = 200 ns (5 MHz), except
; that a few low phases are stretched (idle, FIFO waits, setup work).
; TMSC only changes in a low phase, never in its first tick (so never on
; the clock TCKC falls), and at least 2 ticks before TCKC rises; the only
; TMSC changes with TCKC high are the escape edges.
;
; Host words per message: header = len | ir << 8, then ceil(len/16) words
; of TDI, LSB first.
;
; Page 0: start-up (reset escape, selection escape, activation, TLR->RTI).
; Page 1: one JTAG scan per header word, forever.

.side_set 1

boot:
    set pins, 1         side 0      ; TMSC value 1 before it is driven
    set pindirs, 1      side 0      ; drive TMSC (high)
    ; activation bits OAC,EC,CP LSB first: 0011 0001 0010 -> 0x48C in OSR
    set x, 9            side 0
    in x, 5             side 0      ; ISR = 01001
    set x, 3            side 0
    in x, 5             side 0      ; ISR = 01001 00011
    in null, 2          side 0      ; ISR = 0100 1000 1100 = 0x48C
    mov osr, isr        side 0
    set x, 4            side 0 [4]
    ; ---- reset escape: TCKC high, 10 TMSC edges, 60 ns apart
    nop                 side 1 [2]
rst_esc:
    set pins, 0         side 1 [2]
    set pins, 1         side 1 [1]
    jmp x--, rst_esc    side 1
    set x, 2            side 0 [4]  ; TCKC low 100 ns, TMSC steady
    ; ---- selection escape: TCKC high, 6 TMSC edges
    nop                 side 1 [2]
sel_esc:
    set pins, 0         side 1 [2]
    set pins, 1         side 1 [1]
    jmp x--, sel_esc    side 1
    set x, 11           side 0
    ; ---- 12 activation bits, one per TCKC cycle
act:
    nop                 side 0
    out pins, 1         side 0 [3]
    nop                 side 1 [3]
    jmp x--, act        side 1
    ; ---- TLR -> RTI: packets with TMS 1,1,1,1,1,0
    set x, 31           side 0
    mov osr, x          side 0
    set x, 5            side 0
    ljmp post           side 0

    ; padding up to word 64 (never executed)
    nop side 0
    nop side 0
    nop side 0
    nop side 0
    nop side 0
    nop side 0
    nop side 0
    nop side 0
    nop side 0
    nop side 0
    nop side 0
    nop side 0
    nop side 0
    nop side 0
    nop side 0
    nop side 0
    nop side 0
    nop side 0
    nop side 0
    nop side 0
    nop side 0
    nop side 0
    nop side 0
    nop side 0
    nop side 0
    nop side 0
    nop side 0
    nop side 0
    nop side 0
    nop side 0
    nop side 0
    nop side 0
    nop side 0
    nop side 0
    nop side 0
    nop side 0

.wrap_target
top:                                ; page 1, word 64
    pull block          side 0      ; header: [7:0] len, [8] ir (TCKC low)
    out y, 8            side 0      ; Y = n
    out x, 1            side 0      ; X = ir
    jmp !x, dr          side 0
    set x, 3            side 0      ; IR: TMS 1,1,0,0 (4 packets)
    mov osr, x          side 0
    jmp pre             side 0
dr:
    set x, 1            side 0      ; DR: TMS 1,0,0 (3 packets)
    mov osr, x          side 0
    set x, 2            side 0
    ; ---- constant packets, TMS from OSR (LSB first), X+1 of them, nTDI = 1
pre:
    nop                 side 0      ; bit 1: nTDI
    set pins, 1         side 0
    set pindirs, 1      side 0 [2]
    nop                 side 1 [4]
    nop                 side 0      ; bit 2: TMS
    out pins, 1         side 0 [3]
    nop                 side 1 [4]
    nop                 side 0      ; bit 3: TDO, released
    set pindirs, 0      side 0 [3]
    nop                 side 1 [3]
    jmp x--, pre        side 1
    ; ---- Shift-DR/IR: n packets, TDI bits LSB first
    pull block          side 0      ; first TDI word (explicit; later ones by autopull)
    jmp y--, shift      side 0      ; Y = n - 1
shift:
    out x, 1            side 0      ; bit 1: nTDI
    mov pins, ~x        side 0      ; (TMSC still released: no wire change)
    set pindirs, 1      side 0 [2]
    nop                 side 1 [3]
    jmp !y, last        side 1
    nop                 side 0      ; bit 2: TMS 0
    set pins, 0         side 0 [3]
    nop                 side 1 [4]
    nop                 side 0      ; bit 3: TDO
    set pindirs, 0      side 0 [3]
    nop                 side 1 [3]
    jmp y--, shift      side 1      ; Y != 0 here: always jumps
last:
    nop                 side 0      ; bit 2: TMS 1 (to Exit1)
    set pins, 1         side 0 [3]
    nop                 side 1 [4]
    nop                 side 0      ; bit 3: TDO
    set pindirs, 0      side 0 [3]
    set x, 1            side 1      ; Update, RTI: TMS 1,0 (2 packets)
    mov osr, x          side 1 [3]
    ; ---- constant packets, as pre:
post:
    nop                 side 0
    set pins, 1         side 0
    set pindirs, 1      side 0 [2]
    nop                 side 1 [4]
    nop                 side 0
    out pins, 1         side 0 [3]
    nop                 side 1 [4]
    nop                 side 0
    set pindirs, 0      side 0 [3]
    nop                 side 1 [3]
    jmp x--, post       side 1
.wrap
