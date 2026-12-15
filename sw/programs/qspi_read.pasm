.program qspi_read
; Quad-SPI flash read (command 0x6B, Fast Read Quad Output) at 25 MHz SCK
; (CLKDIV = 0): command and address on IO0, dummy clocks, then 4 bits per
; clock on IO0-IO3, 100 Mbit/s into the packet RAM. Written after
; sign-off, to measure the edge of what fits (docs/new-protocols.md).
; Tested on the model's flash only: no read from a real flash has been
; captured, and the 2-period lag below depends on the board's round trip.
;
; Host words (TX FIFO, autopull 16):
;   n1 - 1        single-wire clocks (32: command + 24-bit address)
;   n1 / 16 words of command and address, MSB first
;   nd - 1        dummy clocks (8 for 0x6B)
;   nq - 1        quad clocks (nq = 4k + 2, so the samples fill whole words)
; Every quad sample lags the clock by 2 SCK periods (device output delay
; plus the 2-flop input synchronizer), so the loop samples twice more
; after the last clock and the first byte the host receives is junk:
; nq + 2 nibbles arrive, (nq + 2) / 4 words, and every byte after the first
; is data.
; The RX FIFO must never fill (a stalled sample would break the fixed lag):
; give the engine an RX DMA into the packet RAM. CS is driven by the host.
; Pins: IO0-IO3 = out_base = set_base = in_base (uio 0-3), SCK = side_base.
; Config: set_count 4, out_count 1, autopull 16, autopush 16, shift left.
.side_set 1
.wrap_target
    out x, 16           side 0      ; single-wire clocks - 1
    set pindirs, 1      side 0      ; drive IO0 only
single:
    out pins, 1         side 0      ; SCK falls: IO0 changes
    jmp x--, single     side 1      ; SCK rises: the flash samples IO0
    out x, 16           side 0      ; dummy clocks - 1
    out y, 16           side 0      ; quad clocks - 1
    set pindirs, 0      side 0      ; release IO0 before the flash drives it
dummy:
    nop                 side 1
    jmp x--, dummy      side 0      ; the last dummy fall: the flash starts
quad:
    in pins, 4          side 1      ; SCK rises: sample (2 periods late)
    jmp y--, quad       side 0      ; SCK falls: the flash sends a nibble
    in pins, 4          side 0 [1]  ; the two nibbles still in flight
    in pins, 4          side 0
.wrap
