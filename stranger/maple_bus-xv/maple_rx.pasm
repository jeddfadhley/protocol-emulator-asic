.program maple_rx
; IN_BASE = 8, so PINS[0] = A and PINS[1] = B. OUT shifts right.
; IN shifts left, autopushing every 16 bits (first byte in bits 15:8).
.define A 0
.define B 1

.wrap_target
    wait 0 edge A
    set x, 3
start_pulse:
    wait 0 edge B
    wait 1 pin B
    jmp x--, start_pulse

    ; The first A edge wait sees the end of start (A rises) before
    ; accepting a fall. A possible initial B data fall is irrelevant.
    set x, 3
length_pair:
    wait 0 edge A
    mov osr, pins
    out null, 1
    in osr, 1
    wait 0 edge B
    in pins, 1
    jmp x--, length_pair
    mov y, isr              ; length, retained in ISR as well

    set x, 11               ; 12 pairs left in the header
word_pair:
    ; Each edge wait must see high first. A zero on the next clock
    ; line is still data from the current bit until the hold expires.
    wait 0 edge A
    mov osr, pins           ; B sampled one clock after A fell
    out null, 1
    in osr, 1
    wait 0 edge B
    in pins, 1              ; A sampled one clock after B fell
    jmp x--, word_pair
    set x, 15               ; 16 pairs per data word
    jmp y--, word_pair      ; test length before decrement

    ; Discard the checksum. B stays low from its last falling edge
    ; through both A pulses and rises only when the bus is idle.
    set x, 3
checksum_pair:
    wait 0 edge A
    wait 0 edge B
    jmp x--, checksum_pair
    wait 1 pin B
.wrap
