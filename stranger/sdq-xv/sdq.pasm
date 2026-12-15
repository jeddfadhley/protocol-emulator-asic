.program sdq
; Engine tick = 8 clocks. IN_BASE and JMP_PIN both point to ui_in[0].
; TIMEOUT = 72, so the 73rd unsuccessful evaluation traps.
.trap classify

.wrap_target
seek_break:
    wait 0 pin 0
    wait 1 pin 0 timeout       ; still low after 584 clocks -> break
    jmp seek_break             ; shorter low, keep looking

classify:
    jmp pin, end_message       ; high timeout in data, low timeout in seek
    wait 1 pin 0               ; rising edge at start of break recovery
bit_loop:
    wait 0 pin 0 timeout [25]  ; next falling edge, or prolonged idle
    in pins, 1                 ; 26 ticks later. Autopush every 8 bits.
    wait 1 pin 0               ; let a long zero finish before rearming
    jmp bit_loop

end_message:
    mov isr, ~null             ; 0xffff is distinct from every 0xXX00 byte
    push block
.wrap
