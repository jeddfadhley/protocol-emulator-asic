; numbers_and_state transmitter: a clocked 14-bit parallel bus.
; OUT_BASE = 0, OUT_COUNT = 14 (pins 0-13 carry the word, LSB on pin 0),
; side-set pin 14 is the clock; the receiver samples on its rising edge.
; 3 ticks per word: data changes while the clock is low, one tick before
; the rising edge, and holds for a tick after it.
.program parallel_tx
.side_set 1
.wrap_target
    pull            side 0  ; next word from the host (clock low while waiting)
    out pins, 14    side 0  ; put the word on pins 0-13
    nop             side 1  ; rising clock edge: the word is sampled
.wrap
