.program i2s_rx
; I2S receiver that follows someone else's clocks: BCLK and WS are read as
; absolute pins (here i2s.pasm on another engine drives them), SD is
; in_base. Written after the hardware was frozen.
; Data is sampled 2-4 clocks after each rising BCLK edge (the input
; synchronizer adds 2): the transmitter changes SD on the falling edge, a
; half bit (16 clocks at 48.8 kHz) earlier, so this is mid-bit.
; Config: CLKDIV 0, in_base = SD, autopush at 16, shift left (MSB first).
; RX words: left, right, left, right, ... (16 bits each, as sent).
; BCLK and WS must be readable: pins 0-7 (uio) or 8-15 (ui_in).
.define BCLK 2
.define WS 3
    wait 1 gpio WS
    wait 0 gpio WS          ; WS fell: the next rise is the right word's LSB
    wait 1 gpio BCLK        ; skip that bit
.wrap_target
    wait 0 gpio BCLK
    wait 1 gpio BCLK
    in pins, 1              ; left MSB first, autopush every 16 bits
.wrap
