; MCS-48 external program-memory fetch cycle (the 8048's bus side).
; Pins: D0-D7 = 0-7 (OUT_BASE 0), A8-A11 = 8-11, ALE = 12, /PSEN = 13.
; Side-set bit 0 = ALE, bit 1 = /PSEN (SIDE_BASE 12). OUT_RIGHT, OUT_COUNT 12.
; Host pushes two words per fetch: the 12-bit address, then the data byte.
.program mcs48_fetch
.side_set 2
    mov pindirs, ~null   side 0b10        ; drive D0-D7, A8-A11; ALE low, /PSEN high
.wrap_target
    pull                 side 0b10        ; wait for an address (bus idle)
    out pins, 12         side 0b11 [1]    ; ALE high, address on D0-7 / A8-11
    pull                 side 0b10 [1]    ; ALE falls: address latched; fetch data word
    out pins, 8          side 0b00 [2]    ; /PSEN low, data byte on D0-D7
    nop                  side 0b10 [1]    ; /PSEN rises: data read
.wrap
