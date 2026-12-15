; Signature-analysis stimulus (HP 5004A style): START, STOP, CLOCK, DATA.
; Pins: SET pins (2) = START (SET_BASE), STOP (SET_BASE+1); side-set (1) =
; CLOCK; OUT pins (1) = DATA. The analyser samples DATA on CLOCK's falling
; edge while the gate is open (START rose ... STOP rose).
;
; Host feeds, per message: one word = number of bits - 1, then the bits,
; LSB first, 16 per word (OUT_RIGHT, autopull at 16).
; A stall (TX FIFO empty) always happens with CLOCK high, so it only
; stretches the clock period; the protocol is fully synchronous.
.program signature_tx
.side_set 1
.wrap_target
    pull            side 1       ; OSR = bit count - 1
    out x, 16       side 1       ; X = bit count - 1, OSR now empty
    set pins, 1     side 1       ; START high, STOP low (gate opens on next falling CLOCK)
bit:
    out pins, 1     side 1  [1]  ; DATA = next bit, CLOCK high (autopull every 16)
    jmp x--, bit    side 0  [1]  ; CLOCK falls: analyser samples DATA
    set pins, 2     side 1  [1]  ; START low, STOP high
    nop             side 0  [1]  ; CLOCK falls: gate closes, signature shown
    set pins, 0     side 1       ; STOP low again
.wrap
