; Engine 2. Pin 0 relative to IN_BASE = DAT. JMP_PIN = CLK.
.program data
.trap monitor
    jmp pin, error
monitor:
    wait any edge 0
.wrap_target
    set flag, 6
    nop [1]
    skip !flag 5                ; x+4: CLK high or first 20 low samples
    jmp error
    wake pin
    wait any edge 0 timeout     ; x+7 through x+19
.wrap
error:
    set flag, 7
    jmp error
