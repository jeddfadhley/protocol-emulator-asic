.program in_feedback
; Control for pemu.certify (formal/certify/RULES-2026-12-16.md): a pin bit read
; by `in` goes to the pins through ISR, and a wait reads pin 0. Data reaches
; a wait through the pad. The timing tool (with the `in` source fix, 21ffbbb6)
; must not accept it, so certify must never certify it.
.wrap_target
    in pins, 1
    mov pins, isr
    wait 1 gpio 0
    set pins, 0      [3]
.wrap
