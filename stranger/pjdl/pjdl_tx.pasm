; PJDL transmitter, mode 1 (data bit 44 us, pad 116 us), line idles low.
; Tick = 4 us (CLKDIV = 199 at 50 MHz): data bit = 11 ticks, pad = 29 ticks.
; Host word (LSB first, SHIFT.OUT_RIGHT): bit 0 = INIT flag (send the three
; frame-initializer sync pads first), bits 8:1 = the data byte.
; SET and OUT both address the data pin (set_count 1, out_count 1).
.program pjdl_tx
.wrap_target
    pull block              ; line low (idle, or the gap after a byte)
    set pins, 1             ; pad tick 1
    out x, 1                ; pad tick 2: X = INIT flag
    set y, 0                ; pad tick 3: one sync pad ...
    skip !xodd              ; pad tick 4
    set y, 3                ; pad tick 5: ... or 3 INIT pads + the byte's pad
    jmp padtail [22]        ; pad ticks 6-28
pad:
    set pins, 1 [27]        ; pad ticks 1-28
padtail:
    set x, 7                ; pad tick 29
    set pins, 0 [9]         ; sync low ticks 1-10
    jmp y--, pad            ; sync low tick 11
bits:
    out pins, 1 [9]         ; data bit, LSB first: 10 ticks
    jmp x--, bits           ; + 1 = 11 ticks
    set pins, 0             ; back to low after the byte
.wrap
