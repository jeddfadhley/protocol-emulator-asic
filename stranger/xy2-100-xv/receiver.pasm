.program xy2_100_rx
.define CLOCK 8
.define SYNC 9

; JMP_PIN = SYNC, IN_BASE = DATA. Shift left without autopush.
.wrap_target
    wait 1 gpio SYNC     ; bit 1 is already in its high clock phase
    jmp falling
shift:
    in pins, 1           ; after 19 shifts only D15..D0 remain
    wait 1 gpio CLOCK    ; leave this low phase before seeking the next
falling:
    wait 0 gpio CLOCK
    jmp pin, shift       ; SYNC high for control and position
    push block           ; SYNC low at parity, so publish without shifting
.wrap
