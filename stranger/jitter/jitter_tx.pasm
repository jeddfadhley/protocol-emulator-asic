.program jitter_tx
; Jitter stimulus: CLK (side-set pin) rises, then after a programmable
; delay SIG (set pin) rises; then both fall together.
; Each TX FIFO word W: SIG rises W + 2 ticks after CLK rises.
; Config: side_base = CLK pin, set_base = SIG pin, set_count = 1.
; Both pins idle low.
.side_set 1
.wrap_target
    pull            side 0      ; wait for a delay word (both low)
    out x, 16       side 0
    nop             side 1      ; CLK rises
dly:
    jmp x--, dly    side 1      ; W + 1 ticks
    set pins, 1     side 1 [3]  ; SIG rises (W + 2 ticks after CLK)
    set pins, 0     side 0 [3]  ; both fall
.wrap
