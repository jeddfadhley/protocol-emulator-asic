.program onewire
; 1-Wire bus master (Maxim/Dallas DS18B20 and friends), standard speed.
; Written after the hardware was frozen: see docs/new-protocols.md.
;
; One tick = 1 us: CLKDIV = 49 at 50 MHz. The DQ pin is open drain with an
; external pull-up (4.7 kOhm): PIN_OUT stays 0 and the program drives the
; direction (1 = pull low).
; Config: out_base = set_base = in_base = DQ, set_count = 1, out_right,
; in_right, X = 0.
;
; Each TX word is one byte, sent and received LSB first in 70 us slots:
;   [0] RESET first (490 us low, then sample the presence pulse)
;   [8:1] ~data. To read a byte, write 0xFF (~data = 0): a read slot is a
;   write-1 slot whose level the master samples.
; Each TX word gives one RX word: [15:8] the byte read back from the bus,
; [7] presence (0 = a device answered; only meaningful with RESET).
;
; Everything is in whole 70 us slots, counted from the slot's falling
; edge (t = 0): a reset is 14 slots (7 low, 7 high, presence sampled at
; t = 0 of the second high slot, 70 us after the release), and the word's
; bookkeeping (push, pull, the RESET test) fits in the last slot's
; recovery time. So words sent back to back stay on one 70 us grid.
.wrap_target
next:
    pull                    ; t = -4 (t = 66 of the slot before)
    out x, 1                ; x = RESET flag
    jmp !x, byte            ; t = -2
    set y, 14               ; t = -1: a reset, 14 slots
    set pindirs, 1  [1]     ; t = 0: 7 slots low (t = 0 .. 489)
rst_low:
    jmp y--, rst_low [31]   ; 15 x 32
    set y, 12       [7]
    set pindirs, 0  [31]    ; t = 490: release; devices answer 15-60 us later
    nop             [31]
    nop             [5]
    in pins, 1              ; t = 560: presence, 70 us after the release
rst_high:
    jmp y--, rst_high [31]  ; 13 x 32
    nop             [1]     ; the first byte slot starts at t = 980
byte:
    set y, 6                ; t = -1
bit:                        ; slots 1-7
    set pindirs, 1  [5]     ; t = 0: every slot starts with 6 us low
    out pindirs, 1  [8]     ; t = 6: release for a 1, keep low for a 0
    in pins, 1      [31]    ; t = 15: sample (a device sending 0 holds the line low)
    nop             [12]
    set pindirs, 0  [8]     ; t = 60: release (end of a write-0 pulse)
    jmp y--, bit            ; t = 69: 70 us slot, 1 us recovery
    set pindirs, 1  [5]     ; slot 8, the same up to t = 60
    out pindirs, 1  [8]
    in pins, 1      [31]
    nop             [12]
    set pindirs, 0  [4]     ; t = 60
    push                    ; t = 65
.wrap
