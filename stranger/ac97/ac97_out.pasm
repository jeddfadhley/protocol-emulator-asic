.program ac97_out
; AC'97 controller output: SYNC + SDATA_OUT, and (standing in for the codec)
; BIT_CLK. One bit = 2 ticks: tick 1 raises BIT_CLK and changes SDATA_OUT
; (and SYNC); tick 2 lowers BIT_CLK, where the receiver samples.
; A frame is 256 bits, 16 TX words, MSB first, autopull at 16.
; SYNC is high for 16 bits: the last bit of the previous frame (bit 255,
; or the preamble's lead bit before the first frame) and bits 0-14.
; Pins: side-set bit 0 = BIT_CLK (side_base), bit 1 = SYNC (side_base + 1),
; SDATA_OUT = out_base. Host config: Y = 238 (constant).
.side_set 2
; ---- preamble: two clocks with SYNC low, then a lead bit with SYNC high
    nop                 side 1
    nop                 side 0
    nop                 side 1
    nop                 side 0
    nop                 side 3          ; SYNC rises with BIT_CLK
    set x, 13           side 2          ; sampled: SYNC = 1 -> frame starts next bit
.wrap_target
a:  out pins, 1         side 3          ; bits 0-13, SYNC high
    jmp x--, a          side 2
    out pins, 1         side 3          ; bit 14, last with SYNC high
    mov x, y            side 2          ; 239 more bits: 15-253
b:  out pins, 1         side 1          ; SYNC falls with BIT_CLK at bit 15
    jmp x--, b          side 0
    out pins, 1         side 1          ; bit 254
    set x, 13           side 0
    out pins, 1         side 3          ; bit 255: SYNC rises for the next frame
    nop                 side 2
.wrap
