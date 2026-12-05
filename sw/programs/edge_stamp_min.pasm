.program edge_stamp_min
; Logic-analyser style edge timestamping: the shipped edge_stamp (4 words)
; in 3. Found by the superoptimiser (tools/superopt/superopt.py edge_stamp),
; which also proved that no 2-word program meets the same spec; written
; after the hardware was frozen (firmware only).
;
; For every rising and falling edge on in_base + 0, pushes the 16-bit TIME
; at which it was seen, starting with the first rising edge (as edge_stamp:
; an initial falling edge is not stamped), so the words alternate rising,
; falling. Same timing as edge_stamp: TIME is read one tick after the edge
; is seen, and edges must be at least 3 ticks apart. With CLKDIV = 0 the
; resolution is one clock.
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
