; Parallel bus transmitter: 8 data lines (OUT_BASE..+7), a clock and an
; active-low reset/frame line, both on side-set:
;   side bit 0 = CLK  (SIDE_BASE),  side bit 1 = nRST (SIDE_BASE + 1)
; Host feeds: one word N-1, then N bytes. nRST is high for the message and
; drops after the last byte, which ends (flushes) the decoder's last item.
; Data change while CLK is low; the decoder samples on the rising edge.
.program parallel_tx
.side_set 2
.wrap_target
    pull            side 0      ; bus in reset, clock low: wait for a count
    out x, 16       side 2      ; leave reset; X = bytes - 1
byte:
    pull            side 2      ; next byte (clock stays low if late)
    out pins, 8     side 2 [1]  ; data valid, clock low (setup)
    jmp x--, byte   side 3 [1]  ; rising edge: the decoder samples here
    nop             side 2 [1]  ; clock low again before reset asserts
.wrap
