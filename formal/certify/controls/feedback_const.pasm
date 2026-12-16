.program feedback_const
; Refusal control for pemu.certify (formal/certify/RULES-2026-12-16.md). The
; timing tool accepts it: no decision reads data. But its wait reads pin 0,
; which the program itself drives (SET, pin 0 on the certify pin map). The
; harness takes waited pins as the same in both chips, so it would assume any
; feedback away: certify must REFUSE it, never pass it.
.wrap_target
    set pins, 1      [3]
    wait 1 gpio 0
    set pins, 0      [3]
.wrap
