; TRIRUN sender, engine 0, CLKDIV 0 (1 tick = 1 clock = 20 ns = 1 sample).
;
; Wire 0 (LINE) via SET pins (SET_BASE 0, SET_COUNT 1).
; Host data: one byte per TX FIFO word, the byte in bits 15..8 (DMA from the
; packet RAM). SHIFT: OUT shifts left (MSB first), PULL_THRESH 8, no autopull.
;
; Registers:
;   X   = 8 + current symbol (0..7 digits, 8 = END), the jump-table index
;   Y   = scratch
;   ISR = digit assembly
;   OSR = data bits (later the C1, C2 bits)
;   CRC V = S, CRC H = T (running sums; only their low 3 bits are used, and
;           the "+8" in X does not change them mod 8)
; Flags: 0 = data used up, check digits loaded; 1 = END chosen.
;
; Every symbol: low run (computes the symbol in a fixed 39 ticks, then jumps
; through tableL into a low sled), high run (jumps through tableH, which is
; addressed by ~X, into a high sled). Runs are 50 + 25*trit ticks.
;
; Layout: page 0 = idle, SYNC, tables and sleds; page 1 = per-symbol work.
; The tables sit at fixed words: tableL at 8..16 (X = 8..16), tableH at
; 47..55 (word 63 - X). Unused words are filled with "nop" and never run.

.program trirun_tx
        jmp idle                ; 0: restart lands here
gap:    set y, 31               ; 1: line low since lowstart; >= 1024 more ticks
gapl:   jmp y--, gapl [31]      ; 2: 32 x 32 = 1024 ticks
        jmp idle                ; 3
        nop                     ; 4 (unused)
        nop                     ; 5 (unused)
        nop                     ; 6 (unused)
        nop                     ; 7 (unused)
; tableL: X = 8 + d  ->  low trit a = d / 3
        jmp sL0                 ; 8  d=0 (0,0)
        jmp sL0                 ; 9  d=1 (0,1)
        jmp sL0                 ; 10 d=2 (0,2)
        jmp sL1                 ; 11 d=3 (1,0)
        jmp sL1                 ; 12 d=4 (1,1)
        jmp sL1                 ; 13 d=5 (1,2)
        jmp sL2                 ; 14 d=6 (2,0)
        jmp sL2                 ; 15 d=7 (2,1)
        jmp sL2                 ; 16 END (2,2)
; idle: wait for the first byte of a message, then SYNC
idle:   pull block              ; 17: the host polls PC0 == 17 before sending
        mov crc, null           ; S = 0
        mov crc, crc swap
        mov crc, null           ; T = 0
        clr flag, 0
        clr flag, 1
        set y, 5
        set pins, 1 [5]         ; SYNC rise: s0 (6 ticks)
syncl:  jmp y--, syncl [31]     ; s6..s197: 6 x 32 ticks
        ljmp lowstart           ; s198 page, s199 jmp; lowstart at s200
; low sleds: entered at t41 (+25a), high edge at 50 + 25a
sL2:    nop [24]
sL1:    nop [24]
sL0:    set pins, 1             ; h0: high edge
        mov pc, ~x [31]         ; h1..h32: word 63 - X = tableH
; high sleds: entered at h34 (+25b), low edge at 50 + 25b
sH2:    nop [24]
sH1:    nop [24]
sH0:    ljmp lowstart [14]      ; page at h34+25b, jmp h35..h49, lowstart h50
        nop                     ; 36 (unused)
        nop                     ; 37
        nop                     ; 38
        nop                     ; 39
        nop                     ; 40
        nop                     ; 41
        nop                     ; 42
        nop                     ; 43
        nop                     ; 44
        nop                     ; 45
        nop                     ; 46
; tableH: word 63 - X = 55 - d  ->  high trit b = d mod 3
        jmp sH2                 ; 47 END (2,2)
        jmp sH1                 ; 48 d=7 (2,1)
        jmp sH0                 ; 49 d=6 (2,0)
        jmp sH2                 ; 50 d=5 (1,2)
        jmp sH1                 ; 51 d=4 (1,1)
        jmp sH0                 ; 52 d=3 (1,0)
        jmp sH2                 ; 53 d=2 (0,2)
        jmp sH1                 ; 54 d=1 (0,1)
        jmp sH0                 ; 55 d=0 (0,0)
        nop                     ; 56 (unused)
        nop                     ; 57
        nop                     ; 58
        nop                     ; 59
        nop                     ; 60
        nop                     ; 61
        nop                     ; 62
        nop                     ; 63
; ---- page 1: the work of one symbol, during its low run (t = ticks after the fall)
lowstart:
        set pins, 0             ; t0: low edge
        jmp !osre, data_a       ; t1: bits left in the OSR
        skip !txdata            ; t2
        jmp data_b              ; t3: more bytes in the FIFO
        skip !flag 0            ; t4: no data left
        jmp nodata2             ; t5: check digits already loaded
        ; data used up: load C1 = S mod 8, C2 = T mod 8 as six more bits
        mov isr, null           ; t6
        in crc, 3               ; t7: S mod 8
        mov crc, crc swap       ; t8
        in crc, 3               ; t9: T mod 8
        mov crc, crc swap       ; t10
        in null, 8              ; t11: ISR = C1 << 11 | C2 << 8
        mov osr, isr            ; t12: OSR count 0
        out null, 2             ; t13: C1 at the top, count 2: empty after 6 bits
        set flag, 0             ; t14
        jmp data                ; t15
data_a: nop [1]                 ; t2, t3
data_b: nop [11]                ; t4..t15
data:   set y, 1                ; t16
        mov isr, y              ; t17: ISR = 1 (becomes 8 + d)
        skip !txdata            ; t18
        pull ifempty noblock    ; t19: refill only if the OSR is empty and a byte waits
        out y, 1                ; t20: bit (0 past the end of the data: padding)
        in y, 1                 ; t21
        skip !txdata            ; t22
        pull ifempty noblock    ; t23
        out y, 1                ; t24
        in y, 1                 ; t25
        skip !txdata            ; t26
        pull ifempty noblock    ; t27
        out y, 1                ; t28
        in y, 1                 ; t29
        mov x, isr              ; t30: X = 8 + d
        mov y, crc              ; t31: S
        mov y, y + x            ; t32: S + 8 + d
        mov crc, y              ; t33: V = S'
        mov crc, crc swap       ; t34: V = T, H = S'
        mov y, y + crc          ; t35: S' + T
        mov crc, y              ; t36: V = T'
        mov crc, crc swap       ; t37: V = S', H = T'
dispatch:
        page 0                  ; t38
        mov pc, x [9]           ; t39..t48 -> tableL at t49, sled at t50... (see sL*)
nodata2:
        skip !flag 1            ; t6
        jmp gapj                ; t7: END already sent: go idle
        set x, 16               ; t8: END
        set flag, 1 [27]        ; t9..t36
        jmp dispatch            ; t37
gapj:   ljmp gap
.wrap
