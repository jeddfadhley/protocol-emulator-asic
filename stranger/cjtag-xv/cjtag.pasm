.program cjtag
; IN_BASE = JMP_PIN = 8 (TCKC). TMSC is bit 1 of PINS.
; Both shifters go right. Every wait for a rise must see low first.
.define TCKC 0
.define TMSC 1

; Find a high interval with exactly six transitions. On a seventh
; transition (including reset), the next rising wait skips the rest.
seek:
    wait 1 edge TCKC
    set x, 6
count:
    wake !pin
    wait any edge TMSC
    jmp pin, changed
    jmp !x, activate
    jmp seek
changed:
    jmp x--, count
    jmp seek

; Read OAC, EC and CP LSB first. CRC holds the expected left-aligned
; value at startup, then serves as a constant 1 for counting shifts.
activate:
    mov isr, null
    set x, 11
activation_bit:
    wait 1 edge TCKC
    mov osr, pins
    out null, 1
    in osr, 1
    jmp x--, activation_bit
    mov x, isr
    mov y, crc
    jmp x!=y, seek
    mov isr, null
    set x, 1
    mov crc, x
    set y, 0

; Ignore the initial TMS ones until Idle. After Update the very
; next packet may already take us to Select-DR (Y still nonzero).
.wrap_target
idle:
    wait 1 edge TCKC         ; nTDI
    wait 1 edge TCKC         ; TMS
    mov osr, pins
    out null, 1
    out x, 1
    wait 1 edge TCKC         ; TDO
    skip xodd
    set y, 1                 ; saw TMS=0
    jmp !y, idle             ; still resetting
    jmp !x, idle             ; still idle

; In Select-DR the TMS bit is the register tag. Keep it in Y[15].
    wait 1 edge TCKC
    wait 1 edge TCKC
    mov osr, pins
    out null, 1
    out x, 1
    mov y, ::x
    wait 1 edge TCKC
    set x, 2                 ; Capture -> Shift
    jmp !y, advance
    set x, 5                 ; also Select-IR -> Capture
advance:
    wait 1 edge TCKC
    jmp x--, advance

shift:
    wait 1 edge TCKC
    mov osr, ~pins           ; nTDI -> TDI
    out null, 1
    in osr, 1
    mov y, y + crc
    wait 1 edge TCKC
    mov osr, pins
    out null, 1
    out x, 1
    wait 1 edge TCKC
    jmp !x, more
    push                     ; final 1..16 bits, left-aligned
    mov isr, y
    push                     ; register tag and total length
    wait 1 edge TCKC         ; Exit1 -> Update
    wait 1 edge TCKC
    wait 1 edge TCKC
.wrap
more:
    push iffull
    jmp shift
