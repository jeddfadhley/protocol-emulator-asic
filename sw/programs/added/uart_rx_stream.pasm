.program uart_rx_stream
; uart_rx for back-to-back frames: the same receiver as uart_rx (8N1, LSB
; first, 8 ticks per bit, byte in bits [7:0], low stop bit -> flag 0 and no
; byte), but after a good stop bit it waits for the next start edge at once
; (tick 77, right after the stop-bit sample at tick 76) instead of at tick 79.
; The byte is moved down in the idle ticks after bit 7 and pushed during the
; next frame's start-bit delay. If no start bit comes within TIMEOUT + 1
; ticks, the wait traps to `flush`, which pushes it (a 1-tick blind spot).
; Config: in_base = jmp_pin = RX pin, in_right, TIMEOUT = 15 (trap at tick 92,
; 1.5 bits after a nominal stop bit ends, so 0- and 1-bit gaps never reach it).
.define FRAME_ERR 0
.trap flush
start:
    wait 0 pin 0            ; falling edge of the start bit
    set x, 6         [10]   ; 12 ticks later we are mid data bit 0
bitloop:
    in pins, 1              ; data bits 0-6
    jmp x--, bitloop [6]
    in pins, 1              ; data bit 7 (tick 68)
    in null, 8       [6]    ; byte down to bits [7:0], in the idle ticks
    jmp pin, good           ; stop bit should be high (tick 76)
    set flag, FRAME_ERR
    mov isr, null
    wait 1 pin 0            ; wait for the line to go idle
    jmp start
good:
    wait 0 pin 0 timeout    ; tick 77: next start bit, or trap to flush
    push noblock            ; the byte just received
    set x, 6         [8]
    jmp bitloop             ; 11 ticks after the wait, as from start
flush:
    push noblock            ; no next frame: push the byte now, wrap to start
