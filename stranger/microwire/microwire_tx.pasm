.program microwire_tx
; Microwire controller (sending side), one frame per command.
; Pins: side-set bit 0 = CS (active high), bit 1 = SK; OUT pin = SI.
; Config: side_base = CS, SK = CS + 1, out_base = SI, out_count = 1,
; autopull with threshold 16, shift left (MSB first).
;
; Host words per frame: N - 1 (N = clocks in the frame, start bit included),
; then ceil(N / 16) data words, MSB first, left-aligned. The unused tail of
; the last word is thrown away by the `pull` that starts the next frame.
;
; One SK period = 4 ticks: 2 low (SI changes at the start), 2 high (the
; device samples SI on the rising edge). CS rises with SK low and falls
; one tick after the last falling SK edge.
.side_set 2
.wrap_target
    pull            side 0 [3]   ; frame length; CS low, SK low (>= 4 ticks)
    out x, 16       side 1       ; CS high
bit:
    out pins, 1     side 1 [1]   ; SK low: next SI bit (autopull every 16)
    jmp x--, bit    side 3 [1]   ; SK high
    nop             side 1       ; SK low, CS still high, before CS falls
.wrap
