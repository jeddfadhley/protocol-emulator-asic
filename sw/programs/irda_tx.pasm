.program irda_tx
; IrDA SIR transmitter (IrDA 1.0 physical layer, 2400-115200 baud).
; Written after the hardware was frozen: firmware only.
;
; The frame is a UART frame (start bit, 8 data bits LSB first, stop bit),
; but on the infrared LED each 0 bit is a short pulse of 3/16 of the bit
; time at the start of the bit, and a 1 bit is no light at all. So the
; start bit is always a pulse, and the stop bit and idle are dark.
;
; One bit is 16 ticks; the LED is lit for exactly 3 of them (3/16):
;   CLKDIV = clk / (16 * baud) - 1
; At 50 MHz: 115200 baud: CLKDIV = 26, 27 clocks per tick, 432 per bit
;            (115,741 baud, +0.47%; IrDA allows 0.87%), pulse 1.62 us
;            (the spec's 3/16 is 1.63 us, minimum 1.41 us);
;            57600: 53 (+0.47%); 38400: 80 (+0.47%); 19200: 162 (-0.15%);
;            9600: 324 (+0.16%), pulse 19.5 us.
; Pins: LED = out_base = set_base (active high: 1 = light), out_count = 1,
; set_count = 1. Config: out_right (LSB first), Y = 0.
; Each TX FIFO word sends its low byte. Back-to-back bytes have exactly one
; stop bit between them; with no data the LED stays dark.
.wrap_target
    pull                    ; wait for a byte (LED dark)
    set x, 0                ; the start bit is a 0
    set y, 8                ; 9 pulse slots: start bit + 8 data bits
bit:
    mov pins, ~x     [2]    ; ticks 0-2: lit for a 0, dark for a 1
    set pins, 0             ; tick 3: dark for the rest of the bit
    out x, 1         [5]    ; the next data bit
    jmp y--, bit     [5]    ; 3 + 1 + 6 + 6 = 16 ticks
    nop              [12]   ; stop bit: 13 ticks here + pull, set, set = 16
.wrap
