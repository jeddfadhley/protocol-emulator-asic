; Z80 bus cycle generator (Chronium, engine 0, CLKDIV 0, 50 MHz: 1 tick = 20 ns)
;
; Pins: set pins 0-4 = /M1 /MREQ /IORQ /RD /WR (SET_BASE 0, SET_COUNT 5),
;       side-set pin 5 = CLK, out pins 7-14 = D0-D7 (OUT_BASE 7, OUT_COUNT 8).
; T-state = 14 clocks (280 ns, 3.57 MHz): high 7 clocks, low 7 clocks.
; Strobes move 1 clock (20 ns) after their CLK edge; data moves 1 clock after
; the T1 rise and is held for the whole cycle (and through the idle low time
; until the next cycle's T1 rise).
; Host word per machine cycle (OUT_RIGHT): [2:0] kind (1 M1, 2 MR, 3 MW,
; 4 IR, 5 IW), [10:3] data byte.
; Clock offsets in the comments are counted from the T1 rising edge (0).
;
; Strobe patterns (bit0 /M1, bit1 /MREQ, bit2 /IORQ, bit3 /RD, bit4 /WR):
;   0x1F idle, 0x1E /M1, 0x14 /M1+/MREQ+/RD, 0x1D /MREQ, 0x15 /MREQ+/RD,
;   0x0D /MREQ+/WR, 0x13 /IORQ+/RD, 0x0B /IORQ+/WR
.program z80bus
.side_set 1

; word 0: restart lands here; go and wait for the first word (no bus cycle)
    jmp disp        side 0      ; 0
; jump table at words 1-5 (out pc lands here); each entry is the T1 rise
    jmp m1          side 1      ; 1  T1 rise
    jmp mr          side 1      ; 2
    jmp mw          side 1      ; 3
    jmp ir          side 1      ; 4
    jmp iw          side 1      ; 5
.wrap_target
disp:
    pull block      side 0      ; CLK low; stalls (clock stopped low) until a word
    out pc, 3       side 0      ; -> table entry, which rises CLK one clock later

m1:                              ; opcode fetch, 4 T
    out pins, 8     side 1      ; 1   opcode on D
    set pins, 0x1E  side 1 [4]  ; 2   /M1 low
    nop             side 0      ; 7   T1 fall
    set pins, 0x14  side 0 [5]  ; 8   /MREQ /RD low
    nop             side 1 [6]  ; 14  T2 rise
    nop             side 0 [6]  ; 21  T2 fall
    nop             side 1      ; 28  T3 rise (opcode sampled)
    set pins, 0x1F  side 1 [5]  ; 29  /M1 /MREQ /RD high together
    nop             side 0      ; 35  T3 fall
    set pins, 0x1D  side 0 [5]  ; 36  refresh: /MREQ low
    nop             side 1 [6]  ; 42  T4 rise
    nop             side 0      ; 49  T4 fall
    set pins, 0x1F  side 0 [2]  ; 50  /MREQ high
    jmp disp        side 0      ; 53  -> pull 54, out pc 55, next T1 rise >= 56

mr:                              ; memory read, 3 T
    out pins, 8     side 1 [5]  ; 1   read data on D
    nop             side 0      ; 7   T1 fall
    set pins, 0x15  side 0 [5]  ; 8   /MREQ /RD low
    nop             side 1 [6]  ; 14  T2 rise
    nop             side 0 [6]  ; 21  T2 fall
    nop             side 1 [6]  ; 28  T3 rise
    nop             side 0      ; 35  T3 fall (data sampled)
    set pins, 0x1F  side 0 [2]  ; 36  /MREQ /RD high
    jmp disp        side 0      ; 39  -> next T1 rise >= 42

mw:                              ; memory write, 3 T
    out pins, 8     side 1 [5]  ; 1   write data on D
    nop             side 0      ; 7   T1 fall
    set pins, 0x1D  side 0 [5]  ; 8   /MREQ low
    nop             side 1 [6]  ; 14  T2 rise
    nop             side 0      ; 21  T2 fall
    set pins, 0x0D  side 0 [5]  ; 22  /WR low
    nop             side 1 [6]  ; 28  T3 rise
    nop             side 0      ; 35  T3 fall
    set pins, 0x1F  side 0 [2]  ; 36  /MREQ /WR high
    jmp disp        side 0      ; 39

ir:                              ; I/O read, 4 T (T1 T2 TW T3)
    out pins, 8     side 1 [5]  ; 1   read data on D
    nop             side 0 [6]  ; 7   T1 fall
    nop             side 1      ; 14  T2 rise
    set pins, 0x13  side 1 [5]  ; 15  /IORQ /RD low
    nop             side 0 [6]  ; 21  T2 fall
    nop             side 1 [6]  ; 28  TW rise
    nop             side 0 [6]  ; 35  TW fall
    nop             side 1 [6]  ; 42  T3 rise
    nop             side 0      ; 49  T3 fall (data sampled)
    set pins, 0x1F  side 0 [2]  ; 50  /IORQ /RD high
    jmp disp        side 0      ; 53

iw:                              ; I/O write, 4 T (T1 T2 TW T3)
    out pins, 8     side 1 [5]  ; 1   write data on D
    nop             side 0 [6]  ; 7   T1 fall
    nop             side 1      ; 14  T2 rise
    set pins, 0x0B  side 1 [5]  ; 15  /IORQ /WR low
    nop             side 0 [6]  ; 21  T2 fall
    nop             side 1 [6]  ; 28  TW rise
    nop             side 0 [6]  ; 35  TW fall
    nop             side 1 [6]  ; 42  T3 rise
    nop             side 0      ; 49  T3 fall
    set pins, 0x1F  side 0 [3]  ; 50  /IORQ /WR high; wraps to pull at 54
.wrap
