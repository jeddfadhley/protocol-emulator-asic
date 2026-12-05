.program ps2_device_tx
; PS/2 device (keyboard/mouse) to host: the device drives CLK and DATA.
; Both lines are open drain with pull-ups: PIN_OUT stays 0 and the program
; drives directions (pindir 1 = pull the line low).
;
; Pins: DATA = out_base = set_base (out_count = 1, set_count = 1),
;       CLK  = side_base (side-set drives its direction).
; One tick = 5 us (CLKDIV = 249 at 50 MHz). One bit = 16 ticks = 80 us
; (12.5 kHz, inside PS/2's 10-16.7 kHz): CLK low 40 us, high 40 us, DATA
; changes in the middle of the high half (20 us before the falling edge;
; the host samples on the falling edge).
; Config: out_right (LSB first), crc_out, CRCPOLY = 0x8000 (a 1-bit CRC:
; CRC[15] accumulates the XOR of every bit sent with `out x, 1`).
; Frame: start 0, 8 data bits LSB first, odd parity, stop 1.
; Feed: one byte per TX FIFO word (bits 7:0).
.side_set 1 pindirs
.wrap_target
    pull               side 0          ; next byte (CLK released = high)
    mov crc, null      side 0          ; parity accumulator = 0
    set pindirs, 1     side 0 [3]      ; start bit: DATA low
    set y, 7           side 1 [7]      ; CLK low 8 ticks: start bit sampled
    nop                side 0 [3]      ; CLK high, first half
bitloop:
    out x, 1           side 0          ; next data bit (also fed to the CRC)
    mov pindirs, ~x    side 0 [2]      ; DATA = bit (drive low when bit = 0)
    nop                side 1 [7]      ; CLK low 8 ticks
    jmp y--, bitloop   side 0 [3]      ; CLK high, first half
    mov pindirs, ::crc side 0 [3]      ; parity: drive low when XOR(data) = 1,
                                       ; so data + parity has an odd count of 1s
    nop                side 1 [7]      ; CLK low: parity sampled
    nop                side 0 [3]      ; CLK high, first half
    set pindirs, 0     side 0 [3]      ; stop bit: release DATA (high)
    nop                side 1 [7]      ; CLK low: stop bit sampled
    nop                side 0 [15]     ; CLK high; gap before the next frame
.wrap
