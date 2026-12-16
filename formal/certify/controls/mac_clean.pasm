.program mac_clean
; Refusal control for pemu.certify (formal/certify/RULES-2026-12-16.md). An
; `mput` of a constant: the timing tool accepts it, but the harness cuts the
; MAC, so certify must REFUSE it.
.wrap_target
    set x, 3
    mput mac.pa, x
    set pins, 1      [3]
    set pins, 0      [3]
.wrap
