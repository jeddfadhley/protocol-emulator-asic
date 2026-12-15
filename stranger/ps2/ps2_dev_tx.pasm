; PS/2 device-to-host frame transmitter (the keyboard/mouse side).
; Side-set pin = CLK, OUT/SET pin = DATA. One bit = 4 ticks:
;   CLK rises, 1 tick later DATA changes, 1 tick later CLK falls (host samples),
;   CLK stays low 2 ticks.
; Frame: start 0, 8 data bits LSB first, odd parity, stop 1.
; Parity: CRC unit as a 1-bit LFSR (CRCPOLY = 0x8000, CRC_OUT on). Every
; `out pins, 1` folds its bit into CRC[15]. Preloaded per frame with X = 0x8000,
; after the 8 data bits CRC[15] = 1 ^ xor(data) = the odd parity bit.
; Host config: out_right, X = 0x8000, crc_poly = 0x8000, crc_out.
.program ps2_dev_tx
.side_set 1
.wrap_target
    pull            side 1          ; wait for a byte; CLK idles high
    mov crc, x      side 1          ; parity accumulator = 1
    set pins, 0     side 1          ; start bit (DATA low while CLK high)
    set y, 7        side 0 [1]      ; CLK falls: start bit
bit:
    nop             side 1          ; CLK rises
    out pins, 1     side 1          ; data bit (also fed to the CRC)
    jmp y--, bit    side 0 [1]      ; CLK falls: data bit
    mov osr, ::crc  side 1          ; CLK rises; CRC[15] -> OSR[0]
    out pins, 1     side 1          ; parity bit
    nop             side 0 [1]      ; CLK falls: parity
    nop             side 1          ; CLK rises
    set pins, 1     side 1          ; stop bit
    nop             side 0 [1]      ; CLK falls: stop; next pull raises CLK
.wrap
