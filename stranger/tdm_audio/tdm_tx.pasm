.program tdm_tx
; TDM audio transmitter (frame-sync pulse one bit before the slot, as in
; DSP/TDM "mode A"): one 16-bit slot per frame, MSB first.
;
; Pins: out_base = DATA (out_count 1), side_base = BCLK, side_base + 1 = FS.
; Side-set value: bit 0 = BCLK, bit 1 = FS.
; Config: shift left (MSB first), no autopull, X need not be preset.
;
; The receiver samples DATA and FS on the rising edge of BCLK. Every pin
; change happens while BCLK is low, one tick before BCLK rises.
; A frame is 17 BCLK periods: one sync period (FS high at the rising edge;
; the decoder discards the bit it samples there) and 16 data bits.
; While the TX FIFO is empty the engine stalls at `pull` with BCLK and FS low.
.side_set 2
.wrap_target
    pull block      side 0b00   ; next sample; BCLK low, FS low
    set x, 15       side 0b10   ; FS high while BCLK is low
    nop             side 0b11   ; BCLK rises with FS high: frame start
bit:
    out pins, 1     side 0b00   ; BCLK falls, FS falls, DATA = next bit
    jmp x--, bit    side 0b01   ; BCLK rises: receiver samples DATA
.wrap
