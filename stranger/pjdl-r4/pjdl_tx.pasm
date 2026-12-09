; PJDL transmitter (mode 1: data bit 44 us, pad bit 116 us), one wire.
; Line idles low. CLKDIV = 99 at 50 MHz: 1 tick = 2 us, so
;   data bit = 22 ticks, pad bit = 58 ticks.
; Config: set_base = out_base = DATA pin, set_count = 1, out_count = 1,
;         out_right (LSB first), autopull off.
; TX word: bit 0 = 1: send the frame init (3 sync pads) before this byte;
;          bits 8..1 = the data byte (sent LSB first).
; Every byte is a sync pad (pad high 58 ticks, low 22 ticks) and 8 data
; bits of 22 ticks each. When the host has nothing queued after a byte, the
; line returns low (idle) at the end of it.
.program pjdl_tx
.wrap_target
next:
    pull                    ; t = 19 of the last bit (stalls here when idle)
    out x, 1                ; t = 20: init flag
    jmp !x, byte            ; t = 21
    set y, 2                ; only before a frame (line already idle low)
initpad:
    set pins, 1 [31]        ; pad: 32 ...
    nop        [25]         ; ... + 26 = 58 ticks
    set pins, 0 [20]        ; low bit: 21 ...
    jmp y--, initpad        ; ... + 1 = 22 ticks
byte:
    set pins, 1 [31]        ; t = 22 of the previous byte's last bit: pad
    nop        [25]
    set pins, 0 [20]        ; sync pad's low bit
    set y, 6                ; 22 ticks
bits:
    out pins, 1 [20]        ; data bits 0-6: 22 ticks each
    jmp y--, bits
    out pins, 1 [16]        ; data bit 7: t = 0..16
    skip txdata             ; t = 17
    set pins, 0             ; t = 18: nothing queued, back to idle low
.wrap
