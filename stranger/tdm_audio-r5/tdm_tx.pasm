; TDM16 audio master transmitter (DSP mode A / I2S-style one-bit delay).
; CLKDIV 0 at 50 MHz: one tick = 20 ns, one bit clock = 4 ticks = 80 ns.
; Side-set 2 bits at SIDE_BASE 8: bit 0 = BCLK (pin 8), bit 1 = FS (pin 9).
; OUT_BASE = SET_BASE = 10 (data), 1 pin. MSB-first, autopull at 16 bits.
; Y = 252 (host, at setup): the bit loop runs Y+1 = 253 bits (bits 1..253).
; Each bit: 2 ticks clock low (data/FS change at the falling edge, 40 ns
; after the rising edge), then 2 ticks clock high (receiver samples on the rise).
.side_set 2

idle:
    set pins, 0      side 0          ; data low; BCLK low, FS low
    set x, 31        side 0
pause:
    jmp x--, pause   side 0 [3]      ; guaranteed pause >= 128 clocks between messages
    pull block       side 0          ; wait for the next message (DMA fills the FIFO)
    nop              side 2 [1]      ; lead-in bit: FS high, clock low
    nop              side 3 [1]      ; rising edge with FS high: frame starts next bit
frame:
    out pins, 1      side 0          ; bit 0 (slot 1 MSB), L1: FS low
    mov x, y         side 0          ; bit 0, L2
    nop              side 1 [1]      ; bit 0, high
bitloop:
    out pins, 1      side 0 [1]      ; bits 1..253, low
    jmp x--, bitloop side 1 [1]      ; high
    out pins, 1      side 0          ; bit 254, L1
    skip !txdata     side 0          ; bit 254, L2: another frame queued?
    jmp more         side 1          ; bit 254, H1 (cancelled when the FIFO is empty)
    nop              side 1          ; bit 254, H2
    out pins, 1      side 0 [1]      ; bit 255 (slot 16 LSB), FS low: last frame
    jmp idle         side 1 [1]      ; bit 255 high: last rising edge of the message
more:
    nop              side 1          ; bit 254, H2
    out pins, 1      side 2 [1]      ; bit 255 low, FS high (next frame follows)
    jmp frame        side 3 [1]      ; bit 255 high, FS high
