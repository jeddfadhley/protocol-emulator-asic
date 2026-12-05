.program ps2_dev_tx
; PS/2 device (keyboard/mouse) to host: the device drives CLK and DATA.
; Both lines are open drain with pull-ups: PIN_OUT stays 0 and the program
; drives directions (pindir 1 = line low, 0 = released/high).
; Pins: DATA = out_base = set_base (set_count 1), CLK = side_base.
; Config: out_right (LSB first). CRC unit: CRCPOLY = 0x8000, CRC_OUT, so
; CRC[15] accumulates the XOR of every bit shifted out (a 1-bit parity).
; One tick = 5 us (CLKDIV 249 at 50 MHz): CLK half period 8 ticks = 40 us,
; 12.5 kHz. DATA changes in the middle of CLK high; the host samples it on
; the falling edge.
; Host feeds one byte per TX FIFO word (bits 7-0).
.side_set 1 pindirs             ; side 1 pulls CLK low
.wrap_target
    pull            side 0      ; wait for a byte; both lines released
    mov osr, ~osr   side 0      ; open drain: a 1 in pindirs drives a 0
    mov crc, null   side 0      ; parity accumulator = 0
    set x, 7        side 0
    set pindirs, 1  side 0 [7]  ; start bit (DATA low), CLK high
    nop             side 1 [7]  ; CLK low: start bit sampled
bit:
    out pindirs, 1  side 0 [7]  ; data bit, LSB first (feeds the CRC)
    jmp x--, bit    side 1 [7]
    ; CRC[15] = XOR of the 8 inverted bits = XOR of the data bits, which is
    ; exactly the inverted odd-parity bit, i.e. the pindir value to send.
    mov osr, ::crc  side 0      ; CRC[15] -> OSR bit 0
    out pindirs, 1  side 0 [6]  ; parity bit
    nop             side 1 [7]
    set pindirs, 0  side 0 [7]  ; stop bit (DATA released, high)
    nop             side 1 [7]
.wrap                           ; pull releases CLK: the final rising edge
