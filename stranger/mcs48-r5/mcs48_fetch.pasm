; MCS-48 (8039/8049 @ 11 MHz) external program fetch, CPU and memory side.
; CLKDIV 0 at 50 MHz: one tick = one clock = 20 ns.
; Pins: 0-7 BUS (D0-D7), 8 ALE, 9 /PSEN, 10-13 P2.0-P2.3 (A8-A11).
; Config: OUT_BASE 0, OUT_COUNT 14, SIDE_BASE 8, OUT_RIGHT, IN shift left.
; Side-set (2 bits, side wins over the instruction's own pin write):
;   side 2 = ALE low /PSEN high (idle), 3 = ALE high, 0 = /PSEN low.
; Host pushes two words per message: addr (12 bits), then data (8 bits).
; Ticks below: t0 = the "mov pins, isr" instruction.
.program mcs48_fetch
.side_set 2
.wrap_target
    pull                    side 2      ; addr word (stalls idle)
    out x, 8                side 2      ; X = A0-A7
    out y, 4                side 2      ; Y = A8-A11
    in y, 4                 side 2
    in null, 2              side 2      ; ISR bits 8,9 (ALE,/PSEN slots) = 0
    in x, 8                 side 2      ; ISR = A11..A8 <<10 | A7..A0
    pull                    side 2      ; data word (stalls idle)
    mov pins, isr           side 2      ; t0: A8-A11 out; BUS value set, still released
    mov pindirs, ~null      side 3 [7]  ; t1-t8: ALE high, BUS drives A0-A7
    nop                     side 3 [1]  ; t9-t10: ALE high 10 clocks (200 ns)
    nop                     side 2 [4]  ; t11-t15: ALE low, address held 100 ns
    mov pindirs, null       side 2      ; t16: BUS released (stops carrying address)
    out pins, 8             side 0 [3]  ; t17-t20: /PSEN low (120 ns after ALE fall); byte set, released
    mov pindirs, ~null      side 0 [7]  ; t21-t28: memory drives byte (80 ns after /PSEN fall)
    nop                     side 0 [7]  ; t29-t36: /PSEN low 20 clocks (400 ns)
    nop                     side 2 [2]  ; t37-t39: /PSEN high, byte held 3 clocks
    mov pindirs, null       side 2 [7]  ; t40-t47: memory releases BUS
    nop                     side 2 [7]  ; t48-t55
    nop                     side 2 [7]  ; t56-t63: next ALE rise >= t72 (tCY 71 clocks)
.wrap
