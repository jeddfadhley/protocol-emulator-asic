; CLK engine (engine 2): drives CLK (pin 8) by side-set and paces the two
; SIG engines with event flags.
; Flags: 0 = S0, 1 = S1 (sync: set exactly 6 clocks before the CLK rising
; edge of a cycle handled by SIG engine 0 / 1), 2 = M0, 3 = M1 (new message:
; SIG engines read the header), 4 = R0, 5 = R1 (SIG engines ready).
; TX FIFO (host, no autopull): P_lo, (n << 8) | P_hi.
; RX FIFO: one word pushed when a message is completely on the wire.
; Generic burst (P >= 50), registers:
;   ISR = H_lo - 4   high half lo count     OSR = H_hi (65536-clock chunks)
;   CRC = H_lo - 15  low half lo count      CRC_X (swap) = cycles left
; P = 10 burst: fully unrolled, X = cycles left, Y = 0.
.program clk
.side_set 1
start:
    pull block        side 0   ; P_lo
    out isr, 16       side 0   ; ISR = P_lo
    pull block        side 0   ; W = (n << 8) | P_hi
    out null, 4       side 0
    out y, 4          side 0   ; Y = n
    out null, 5       side 0
    out x, 2          side 0   ; X = P_hi[2:1] = H_hi
    mov crc, x        side 0
    out x, 1          side 0   ; X = P_hi[0]
    in x, 1           side 0   ; ISR = H_lo (IN_RIGHT)
    mov osr, crc      side 0   ; OSR = H_hi
    jmp y--, h1       side 0   ; Y = n - 1
h1: mov crc, y        side 0
    mov crc, crc swap side 0   ; CRC_X = n - 1
    set flag, 2        side 0   ; M0: SIG engines, read the header
    set flag, 3        side 0   ; M1
    mov x, isr        side 0   ; X = H_lo
    set y, 5          side 0
    ljmp x!=y, gen    side 0   ; H = 5 only for P = 10

; ---- P = 10: H = 5, every cycle exactly 10 clocks ----
    mov crc, crc swap side 0
    mov x, crc        side 0   ; X = n - 1
    set y, 0          side 0
    wait 1 flag 4     side 0   ; both SIG engines ready
    wait 1 flag 5     side 0
    set flag, 0        side 0 [4]   ; t0-6 .. t0-2
    nop               side 0       ; t0-1
PA: nop               side 1 [2]   ; t .. t+2   CLK rises (even cycle)
    skip x==y         side 1       ; t+3        last cycle: no sync
    set flag, 1        side 1       ; t+4 = next rise - 6
    nop               side 0       ; t+5        CLK falls
    jmp x--, PA2      side 0       ; t+6
    jmp exit10        side 0
PA2: nop              side 0 [2]   ; t+7 .. t+9
PB: nop               side 1 [2]   ; t+10       CLK rises (odd cycle)
    skip x==y         side 1
    set flag, 0        side 1
    nop               side 0
    jmp x--, PB2      side 0
    jmp exit10        side 0
PB2: nop              side 0 [1]
    jmp PA            side 0
exit10:
    nop               side 0 [3]   ; past the last SIG fall and P after the rise
    push block        side 0
    ljmp start        side 0

; filler (never executed): the generic burst starts page 1 (word 64)
    jmp start side 0
    jmp start side 0
    jmp start side 0
    jmp start side 0
    jmp start side 0
    jmp start side 0
    jmp start side 0
    jmp start side 0
    jmp start side 0
    jmp start side 0
    jmp start side 0
    jmp start side 0
    jmp start side 0
    jmp start side 0
    jmp start side 0
    jmp start side 0
    jmp start side 0
    jmp start side 0

; ---- generic: P >= 50 (H >= 25), page 1 ----
gen:
    set y, 3          side 0
    mov y, ~y         side 0   ; -4
    mov x, x + y      side 0
    mov isr, x        side 0   ; ISR = H_lo - 4
    set y, 10         side 0
    mov y, ~y         side 0   ; -11
    mov x, x + y      side 0
    mov crc, x        side 0   ; CRC = H_lo - 15
    wait 1 flag 4     side 0
    wait 1 flag 5     side 0
    set flag, 0        side 0 [4]   ; t0-6 .. t0-2
    nop               side 0       ; t0-1
GA: mov x, isr        side 1   ; t       CLK rises (even cycle)
    mov y, osr        side 1   ; t+1
GAH: jmp x--, GAH     side 1   ; t+2 .. t+2+loH
    jmp !y, GAF       side 1   ; t+3+loH
    jmp y--, GAK      side 1   ; 65536-clock chunk
GAK: set x, 5         side 1
    mov x, ~x         side 1
    jmp GAH           side 1
GAF: mov x, crc       side 0   ; t+H     CLK falls
    mov y, osr        side 0
GAL: jmp x--, GAL     side 0
    jmp !y, GAE       side 0
    jmp y--, GAK2     side 0
GAK2: set x, 5        side 0
    mov x, ~x         side 0
    jmp GAL           side 0
GAE: mov crc, crc swap side 0  ; E = t+H+4+loL = t+P-11
    mov x, crc        side 0   ; cycles left
    jmp x--, GAM      side 0
    jmp exitg         side 0
GAM: mov crc, x       side 0
    mov crc, crc swap side 0
    set flag, 1        side 0 [4]   ; E+5 = t+P-6
    nop               side 0
GB: mov x, isr        side 1   ; CLK rises (odd cycle)
    mov y, osr        side 1
GBH: jmp x--, GBH     side 1
    jmp !y, GBF       side 1
    jmp y--, GBK      side 1
GBK: set x, 5         side 1
    mov x, ~x         side 1
    jmp GBH           side 1
GBF: mov x, crc       side 0
    mov y, osr        side 0
GBL: jmp x--, GBL     side 0
    jmp !y, GBE       side 0
    jmp y--, GBK2     side 0
GBK2: set x, 5        side 0
    mov x, ~x         side 0
    jmp GBL           side 0
GBE: mov crc, crc swap side 0
    mov x, crc        side 0
    jmp x--, GBM      side 0
    jmp exitg         side 0
GBM: mov crc, x       side 0
    mov crc, crc swap side 0
    set flag, 0        side 0 [4]
    jmp GA            side 0
exitg:
    nop               side 0 [7]   ; past the last SIG fall and P after the rise
    push block        side 0
    ljmp start        side 0
