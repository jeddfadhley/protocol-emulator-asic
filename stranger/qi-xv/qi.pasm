; Qi demodulated input on IN_BASE = JMP_PIN = 8. One tick = 10 us.
.program qi
.trap packet_end

; Idle is low. Each preamble ONE rises, then falls before +320 us.
; The first high that persists is the header start ZERO.
.wrap_target
preamble:
    wait 1 pin 0 [31]
    jmp pin, start
    jmp preamble

start:
    set x, 7
data:
    wait any edge 0 timeout
    jmp pin, high [31]   ; level at +10 us, then sample again at +330 us
    in pins, 1           ; started low, a high now means ONE
    jmp next
high:
    mov y, ~pins         ; started high, a low now means ONE
    in y, 1
next:
    jmp x--, data
    in null, 8           ; IN_RIGHT puts the eight LSB-first bits in [7:0]
    push

    ; Re-arm inside each second half, ignoring possible mid-cell edges.
    wait any edge 0 [31] ; parity
    wait any edge 0 [31] ; stop
    wait any edge 0 [31] ; next start, or closing edge of the last stop
    jmp start

; After the closing edge, any release is already over before we arm
; for data bit 0. Silence trips the timeout and delimits the packet.
packet_end:
    mov isr, ~null
    push
.wrap
