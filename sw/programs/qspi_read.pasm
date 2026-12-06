.program qspi_read
.pipelined
; Quad-SPI flash read (command 0x6B, Fast Read Quad Output) with 25 MHz SCK
; in the data phase (CLKDIV = 0): command and address on IO0, dummy
; clocks, then 4 bits per clock on IO0-IO3, 100 Mbit/s into the packet RAM.
; Written after sign-off, to measure the edge of what fits
; (docs/new-protocols.md).
;
; Timing (v5 fetch pipeline, docs/isa.md 2.1a: a taken jump at CLKDIV 0
; takes 2 ticks): the command and dummy loops close with a taken jump, so
; their SCK period is 3 ticks (16.7 MHz; the flash only needs a minimum
; period). The quad loop is the `.wrap` region, which is free: every quad
; SCK period is exactly 2 ticks (high 1, low 1), 25 MHz. It has no count:
; it runs until the RX DMA has taken the words the host asked for, then
; fills the RX FIFO and stalls. The host then raises CS and, before the
; next read, flushes the FIFOs and restarts the engine
; (pemu/more/limits.py, qspi_read).
;
; Host words (TX FIFO, autopull 16):
;   n1 - 1        single-wire clocks (32: command + 24-bit address)
;   n1 / 16 words of command and address, MSB first
;   nd - 1        dummy clocks (8 for 0x6B)
; Every quad sample lags the clock by 2 SCK periods (device output delay
; plus the 2-flop input synchronizer), so the first byte the host receives
; (the first 2 samples) is junk and every byte after it is data: for
; nbytes data bytes the host sets the RX DMA to (nbytes + 1) / 2 words.
; The RX FIFO must not fill before the DMA is done (a stalled sample would
; break the fixed lag): give the engine an RX DMA into the packet RAM.
; CS is driven by the host.
; Pins: IO0-IO3 = out_base = set_base = in_base (uio 0-3), SCK = side_base.
; Config: set_count 4, out_count 1, autopull 16, autopush 16, shift left.
.side_set 1
    out x, 16           side 0      ; single-wire clocks - 1
    set pindirs, 1      side 0      ; drive IO0 only
single:
    out pins, 1         side 0      ; SCK falls: IO0 changes (1 tick)
    jmp x--, single     side 1      ; SCK rises: the flash samples IO0 (2 ticks taken)
    out x, 16           side 0      ; dummy clocks - 1
    set pindirs, 0      side 0      ; release IO0 before the flash drives it
dummy:
    nop                 side 1
    jmp x--, dummy      side 0      ; 2 ticks taken; the last dummy fall
                                    ; (not taken, 1 tick): the flash starts
.wrap_target
    in pins, 4          side 1      ; SCK rises: sample (2 periods late)
    nop                 side 0      ; SCK falls: the flash sends a nibble
.wrap
