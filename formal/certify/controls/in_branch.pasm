.program in_branch
; Control for pemu.certify (formal/certify/RULES-2026-12-16.md): the example of
; the `in` source bug (fixed in 21ffbbb6). A pin bit reaches X through ISR and a
; jump reads X, so data moves the next edge. The timing tool must not accept it;
; with --force the prover must find the leak (FAIL).
.wrap_target
    in pins, 1
    mov x, isr
    jmp !x, short
    set pins, 1      [7]
short:
    set pins, 0
.wrap
