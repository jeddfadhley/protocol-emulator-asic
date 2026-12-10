.program mclk
; A codec's master clock (SYS_MCLK): a square wave on the side-set pin,
; 2 ticks a period. Written after the hardware was frozen.
; CLKDIV = 1: 4 clocks a period, 12.5 MHz at 50 MHz. That is exactly 256 x
; the 48.828 kHz frame rate of i2s.pasm at CLKDIV 15 (1,024 clocks a frame),
; and 768 x its 16.276 kHz rate at CLKDIV 47, so the codec sees an MCLK
; locked to its bit and frame clocks (the SGTL5000 needs that in I2S slave
; mode). Config: side_base = the MCLK pin. Nothing else.
.side_set 1
.wrap_target
    nop     side 1
    nop     side 0
.wrap
