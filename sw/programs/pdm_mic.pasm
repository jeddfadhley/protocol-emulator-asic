.program pdm_mic
; PDM digital microphone input (MP34DT0x / IM69D130 style), mono.
; The chip drives the PDM clock and latches the 1-bit data on the RISING
; clock edge: the microphone drives its next bit after the falling edge
; (within tDV) and the chip takes it as the clock goes high. (A second
; microphone set to the other channel would drive while the clock is high
; and be latched on the falling edge.)
;
; One clock period is 20 ticks, 50% duty. At 50 MHz:
;   CLKDIV = 0: 2.5 MHz PDM clock; CLKDIV = 1: 1.25 MHz.
; The data seen by `in` is the pin about 2 clocks before the rising edge
; (the input synchronizer), so at 2.5 MHz the microphone must drive its bit
; within 120 ns of the falling edge (tDV; MP34DT0x-class parts are faster)
; and hold it until the rising edge. CLKDIV = 1 doubles that margin.
; Config: side_base = CLK pin (uo_out), in_base = DATA pin (ui_in),
;   autopush, PUSH_THRESH = 16, shift left: the first bit is bit 15.
;   An RX DMA moves each word to the packet RAM: capture with no host.
.side_set 1
    nop             side 1 [9]  ; one clock pulse before the first bit
.wrap_target
    nop             side 0 [9]  ; clock low: the microphone drives its bit
    in pins, 1      side 1 [9]  ; rising edge: latch it
.wrap
