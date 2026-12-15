; One instance for each wire. ME and OTHER are the corresponding flag
; numbers (0=Z, 1=O), supplied at assembly. Pin 0 relative is the raw
; wire. JMP_PIN is the delayed NRZ sample of that same wire (pin 12).
.program rail
.define EARLY 2
.define BIT 3
.define ERROR 7

; Times relative to the tick on which this engine sees a raw transition.
; NRZ rephases on every change and samples at +31, visible at +32.
; At +32 the new level must be present on BOTH inputs to keep waiting.
; If the wire glitched during +1..+31, the sample was postponed and
; WAKE sees the old level. This synthesizes an early edge at +32,
; which the frame engine rejects just like an actual edge at +32.
.wrap_target
    wait 1 pin 0
    set flag, ME [4]      ; +1  hold identity through +30
    set flag, EARLY       ; +6
    skip !flag OTHER      ; +7  includes simultaneous transitions
    set flag, ERROR
    set flag, BIT [20]    ; +9
    clr flag, ME          ; +30
    wake !pin             ; +31  require NRZ high
    wait 0 pin 0          ; +32 or later

    set flag, ME [4]
    set flag, EARLY
    skip !flag OTHER
    set flag, ERROR
    set flag, BIT [20]
    clr flag, ME
    wake pin              ; require NRZ low
.wrap
