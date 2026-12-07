.program sda2506_tx
; Siemens SDA 2506 controller: shifts a 16-bit command word, then pulses CE
; low with DATA held at the level that selects write (0) or erase (1).
; Pins: side-set = CLK, out = DATA, set = CE. Idle: CLK low, CE high.
; Config: side_base = CLK, out_base = DATA (out_count 1), set_base = CE
; (set_count 1), out_right (LSB first). Each command is two TX words:
;   word 1: bits 0-7 data, bits 8-14 address, bit 15 CB (sent bit 0 first)
;   word 2: bit 0 = DATA level while CE falls (0 write, 1 erase)
; The 16th bit is the last one clocked, so the decoder sees it as CB.
.side_set 1
.wrap_target
    pull block      side 0
    set x, 15       side 0
bit:
    out pins, 1     side 0 [3]   ; DATA changes with CLK low
    jmp x--, bit    side 1 [3]   ; CLK high: the device samples DATA
    pull block      side 0
    out pins, 1     side 0 [3]   ; DATA level for the CE fall
    set pins, 0     side 0 [15]  ; CE low: execute
    set pins, 1     side 0 [15]  ; CE high again: command mode
.wrap
