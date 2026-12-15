.program rc6
; ui_in[0] -> IN_BASE = JMP_PIN = 8. One tick = 1000 clocks = 20 us.
; Mark is low. Times in t below count from the leader's falling edge.
.trap idle
.wrap_target
idle:
    wait 1 pin 0
    wait 0 pin 0 [29]
    mov isr, null [29]
    nop [29]
    jmp pin, idle               ; still low at 1.8 ms only for the leader
    wait 1 pin 0 timeout        ; end of 6t mark
    wait 0 pin 0 timeout        ; 8t, start of start bit

    ; Arm each wait 32 ticks after the preceding midpoint.
    ; This overlooks any transition between adjacent bits.
    wait 1 pin 0 timeout [31]   ; 9t, start = 1
    wait 0 pin 0 timeout [31]   ; 11t, mode = 000
    wait 0 pin 0 timeout [31]   ; 13t
    wait 0 pin 0 timeout [31]   ; 15t

    wait any edge 0 timeout     ; 18t, middle of double-width trailer
    in pins, 1                  ; high after the edge means 1
    mov y, isr                  ; save toggle until the frame is complete
    mov isr, null [25]
    set x, 15 [25]              ; arm at +55 ticks, past the 20t boundary

data:
    wait any edge 0 timeout     ; 21t, 23t, ..., 51t
    in pins, 1                  ; shift left, address then command
    jmp x--, data [29]          ; 1 + 1 + 30 = 32 ticks between waits

    push block                  ; bits 15..8 address, 7..0 command
    mov isr, y
    push block                  ; bit 0 toggle
.wrap
