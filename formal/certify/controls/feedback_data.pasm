.program feedback_data
; Refusal control for pemu.certify (formal/certify/RULES-2026-12-16.md). An
; `out` writes TX data to pin 0 and a wait reads pin 0: the pad's read-back
; carries data into a wait. The timing tool flags it (its feedback rule); run
; with --force, certify must still REFUSE it at job derivation.
.wrap_target
    pull
    out pins, 1
    wait 1 gpio 0
    set pins, 0      [3]
.wrap
