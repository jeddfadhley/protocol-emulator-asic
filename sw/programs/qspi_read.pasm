.program qspi_read
; Quad-SPI flash read (command 0x6B, Fast Read Quad Output) at 25 MHz SCK
; (CLKDIV = 0): command and address on IO0, dummy clocks, then 4 bits per
; clock on IO0-IO3, 100 Mbit/s into the packet RAM. Written after
; sign-off, to measure the edge of what fits (docs/new-protocols.md).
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
; Command and short dummy phases share a two-instruction clock loop
; (cached TRAP target). The command exhausts an integral number of OSR
; words. For 1..15 dummy clocks OSR starts with 16 zeros, so it ends
; nonempty: JMP !osre selects quad on the last falling edge. IO0 is
; released throughout the dummy phase. Larger counts use a counted
; fallback with the same last-fall-to-first-sample spacing.
.pipelined
.trap single
.side_set 1
entry:
    pull                side 0      ; discard any remaining dummy bits
    out x, 16           side 0      ; single-wire clocks - 1
    set pindirs, 1      side 0
single:
    out pins, 1         side 0      ; command bit, or dummy with OE=0
    jmp x--, single     side 1
    jmp !osre, quad     side 0      ; one tick taken or falling through
    out x, 16           side 0      ; dummy clocks - 1
    set y, 15           side 0
    skip x<y            side 0
    jmp custom          side 0      ; 16+ dummy clocks
    out y, 16           side 0      ; quad clocks - 1
    set pindirs, 0      side 0
    mov osr, null       side 0      ; 16 zero bits, no further TX word consumed
    jmp single          side 0
.wrap_target
quad:
    in pins, 4          side 1
    jmp y--, quad       side 0
    in pins, 4          side 0 [1]  ; two samples still in flight
    in pins, 4          side 0
    jmp entry           side 0      ; idle low until the next command
custom:
    out y, 16           side 0
    set pindirs, 0      side 0
    jmp x--, count      side 0      ; reserve the final fast dummy pulse
count:
    nop                 side 1
    jmp x--, count      side 0
    nop                 side 1
    jmp quad            side 0      ; last falling edge, then quad sample
.wrap
