.program jtag
; IEEE 1149.1 JTAG probe: clocks TCK and drives TMS and TDI from host
; words, and captures TDO. Written after the hardware was frozen.
;
; Each TCK cycle is 4 ticks: TCK falls (tick 3 of the previous cycle),
; TMS/TDI change one tick later (tick 0), TCK rises (tick 1: the TAP samples
; TMS and TDI), and TDO is sampled one tick after the rise (tick 2). TDO
; changes on the falling edge, so the sample is taken 3 ticks after it
; changed, which covers the TAP's clock-to-output delay plus the chip's
; 2-clock input synchronizer.
; CLKDIV = 1: TCK = 6.25 MHz at 50 MHz (TMS/TDI setup 40 ns, hold 120 ns;
; TDO is sampled 120 ns after the falling edge, of which the synchronizer
; takes about 60 ns, so the TAP's TCK-to-TDO delay may be up to 40 ns).
; CLKDIV = 2: 4.17 MHz, TDO delay up to 100 ns, for slow parts or long
; cables. CLKDIV = 0 (12.5 MHz) is too fast: TDO would be sampled before it
; has passed the synchronizer.
; Pins: TCK = side_base, TMS = out_base, TDI = out_base + 1, TDO = in_base.
; Config: out_right, in_right, autopull and autopush at 16.
;
; A command word is n - 1 (n = 1 to 64 TCK cycles), followed by
; ceil(n / 8) data words, each holding 8 cycles LSB first as bit pairs:
; bit 2k = TMS, bit 2k + 1 = TDI of cycle k.
; The RX FIFO gets floor(n / 16) + 1 words of TDO, one bit per cycle, LSB
; first; the last word holds the final n mod 16 bits in its top bits (it is
; 0 when n is a multiple of 16).
; Between commands there is one idle 4-tick cycle with TCK low (push,
; pull, count), so commands sent back to back stay on one 4-tick grid.
; If the host is slow to supply data, the engine waits with TCK low, which
; JTAG allows (TCK may stop in either phase; the TAP is fully static).
; The host builds TAP state moves and IR/DR scans from these commands: see
; sw/pemu/more/jtag.py.
.side_set 1
.wrap_target
    pull                side 0
    out x, 16           side 0 [1]  ; x = n - 1; the next OUT autopulls data
cycle:
    out pins, 2         side 0      ; TMS, TDI change while TCK is low
    nop                 side 1      ; TCK rises: the TAP samples TMS and TDI
    in pins, 1          side 1      ; sample TDO (set at the last falling edge)
    jmp x--, cycle      side 0      ; TCK falls: the TAP changes TDO
    push                side 0      ; the last, partial word
.wrap
