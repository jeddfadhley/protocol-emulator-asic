.program tdm_sync
; Engine 1. Pin 12 is the previous tick's FS. JMP_PIN selects it.
.wrap_target
    wait 1 gpio 8         ; t = first high sample of BCLK
    jmp pin, found        ; t+1, test FS as it was at t
    wait 0 gpio 8         ; t+2 or later, rearm on low
.wrap

found:
    set flag, 0           ; t+2, visible to the reader at t+3
done:
    jmp done              ; further sync pulses overlap payload
