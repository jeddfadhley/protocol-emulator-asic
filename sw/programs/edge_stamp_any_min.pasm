.program edge_stamp_any_min
; Edge timestamping in 2 words. Found by the superoptimiser
; (tools/superopt/superopt.py edge_stamp_any), which also showed that no
; 1-word program meets the same spec. Firmware only (frozen v4 chip).
; Same robustness caveat as edge_stamp_min: correct for edges >= 3 ticks
; apart with the RX FIFO drained; a missed edge flips the R/F parity.
;
; Differs from edge_stamp / edge_stamp_min in ONE way: it stamps every edge
; from the start, including a falling edge before the first rising one, so
; the first word may be a falling edge (the host tells which from the
; starting level, PIN_IN, read before starting). Otherwise the same: TIME
; is read one tick after the edge is seen, edges at least 3 ticks apart.
; Config: in_base = the signal, autopush, push_thresh 16.
.wrap_target
    wait any edge 0     ; any change of level
    in time, 16         ; stamp it (autopush)
.wrap
