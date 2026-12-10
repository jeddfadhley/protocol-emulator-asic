; TLC5620 serial-interface receiver (LDAC low, LOAD-controlled update).
; Engine 0, CLKDIV 0 (one tick = one 20 ns clock).
;   IN_BASE = 9: pin index 0 = DATA (ui_in[1], pin 9), index 1 = LOAD (pin 10),
;                index 15 = CLK (ui_in[0], pin 8; pin waits wrap mod 16).
;   JMP_PIN = 10 (LOAD).
; Every CLK falling edge shifts DATA into the ISR (MSB first, new bit at bit 0;
; the ISR keeps the newest 16 bits). A LOAD falling edge pushes the ISR: its low
; 11 bits are the latched word A1 A0 RNG D7..D0. RX DMA moves each word to the
; packet RAM. The program never drives a pin (no set/out/side-set to pins).
.program tlc5620_rx
.wrap_target
top:
    wake !pin           ; LOAD low also ends the next wait
    wait 1 pin 15       ; CLK high (or LOAD fell)
    jmp pin, clk_hi     ; LOAD still high: this is a clock pulse
    push block          ; LOAD fell: hand over the word, clear the ISR
    wait 1 pin 1        ; LOAD back high
    jmp top
clk_hi:
    wait 0 pin 15       ; CLK falling edge
    in pins, 1          ; DATA as it was 1 clock after the fall (hold >= 3 clocks)
.wrap
