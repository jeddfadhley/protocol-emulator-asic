.program edge_stamp_min
; Logic-analyser style edge timestamping: the shipped edge_stamp (4 words)
; in 3. Found by the superoptimiser (tools/superopt/superopt.py edge_stamp),
; which also showed that no 2-word program from its instruction subset
; meets the same spec (tools/superopt/RESULTS.txt); firmware only.
;
; For every rising and falling edge on in_base + 0, pushes the 16-bit TIME
; at which it was seen, starting with the first rising edge (as edge_stamp:
; an initial falling edge is not stamped), so the words alternate rising,
; falling. TIME is read one tick after the edge is seen, as in edge_stamp.
;
; NOT an unconditional drop-in for edge_stamp. It gives the same words only
; when edges are at least 3 ticks apart and the RX FIFO is drained (DMA or
; host) so the engine never stalls. If it misses an edge (a 1-2 tick pulse,
; or a stall on a full RX FIFO), its rising/falling parity flips for good:
; after a 2-tick high glitch it pushes R, R, F, R, ... where edge_stamp,
; whose waits name the direction, resynchronises to R, F, R, F.
;
; What the third word buys: the solver also found a 2-word program
; (edge_stamp_any_min: wait any edge / in time) if an initial falling edge
; may be stamped; `wait 1 edge 0` at the start only restores edge_stamp's
; "first word is a rising edge" rule.
; Config: in_base = the signal, autopush, push_thresh 16 (as edge_stamp).
;
; The solver's trick: after the first rising edge every edge is the
; opposite of the last one, so one `wait any edge` replaces edge_stamp's
; `wait 1 edge` / `wait 0 edge` pair, and only the first wait needs a
; direction.
    wait 1 edge 0       ; the first rising edge (needs a 0 seen first)
.wrap_target
    in time, 16         ; stamp it (autopush)
    wait any edge 0     ; then every edge after it
.wrap
