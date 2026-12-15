; JTAG (IEEE 1149.1) test bus controller: drives TCK, TMS, TDI.
; Engine 0, CLKDIV 0 (one tick = one 20 ns clock).
; side-set 2 bits at pin 8: bit 0 = TCK (pin 8), bit 1 = TMS (pin 9).
; OUT pins: TDI (pin 10), OUT_RIGHT (LSB first), autopull at 16.
; Every TCK pulse: low >= 3 clocks, high 3 clocks, period >= 6 clocks
; (120 ns, 8.3 MHz). TMS and TDI change only in TCK-low instructions, never
; on the clock TCK rises.
; Host words per scan: header = n | (IR << 9), then ceil(n/16) words of TDI,
; least significant bit first.
.side_set 2
    set x, 5            side 0b10       ; TAP reset: TMS=1
rst:
    nop                 side 0b10 [2]   ; TCK low
    jmp x--, rst        side 0b11 [2]   ; 6 rising edges with TMS=1 -> Test-Logic-Reset
    nop                 side 0b00 [2]   ; TMS=0
    nop                 side 0b01 [2]   ; rise -> Run-Test/Idle
.wrap_target
main:
    out x, 9            side 0b00       ; n (stalls here, TCK low, until a scan arrives)
    out y, 7            side 0b00       ; Y = 1 for IR, 0 for DR
    nop                 side 0b10 [2]   ; TMS=1
    jmp !y, dr          side 0b11 [2]   ; rise -> Select-DR-Scan
    nop                 side 0b10 [2]   ; TMS=1
    nop                 side 0b11 [2]   ; rise -> Select-IR-Scan
dr:
    nop                 side 0b00 [2]   ; TMS=0
    nop                 side 0b01 [2]   ; rise -> Capture
    nop                 side 0b00 [2]   ; TMS=0
    jmp x--, sh         side 0b01 [2]   ; rise -> Shift; X = n - 1 (X >= 1 so it always jumps)
sh:
    jmp !x, last        side 0b00       ; TCK low; last bit?
    out pins, 1         side 0b00 [1]   ; TDI = next bit (autopull)
    jmp x--, sh         side 0b01 [2]   ; rise: shift with TMS=0 (X >= 1: always jumps)
last:
    out pins, 1         side 0b10 [2]   ; TDI = bit n-1, TMS=1
    nop                 side 0b11 [2]   ; rise: shift last bit -> Exit1
    nop                 side 0b10 [2]   ; TMS=1
    nop                 side 0b11 [2]   ; rise -> Update (updates on the next fall)
    nop                 side 0b00 [2]   ; TCK falls, TMS=0
    nop                 side 0b01 [2]   ; rise -> Run-Test/Idle
discard:                                ; drop the unused bits of the last word
    jmp !osre, dbit     side 0b00       ; TCK falls and stays low
    jmp main            side 0b00
dbit:
    out null, 1         side 0b00
    jmp discard         side 0b00
.wrap
