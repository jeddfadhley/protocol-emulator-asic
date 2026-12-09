.program dmx_bridge_rx
; DMX512 receiver for an engine-to-engine bridge: dmx_rx, run at full clock
; speed so the start bit of every slot is caught to the clock, with the
; kept channels written to the packet RAM by this engine's RX DMA and a
; flag raised for the transmitting engine after each frame.
;
; CLKDIV = 0 at 50 MHz: one DMX bit (4 us) is 200 ticks. Each bit is an
; `in` plus a counted delay (Y). A slot's bits are sampled 300 + 200 k
; ticks after the tick that sees its start bit, so the middle of each bit.
; Pins: DMX data = in_base = jmp_pin. Config: in_right, TIMEOUT = 2000
; (40 us: longer than a slot of zeros, 36 us; a break is at least 88 us).
; The host sets the CRC register to M (channels kept) and writes N + M - 1
; to the TX FIFO once, N being the first channel kept (1-512).
;
; Per frame, after the last kept channel: 4 pad words (0xFFFF), then flag 1
; on even frames and flag 2 on odd ones (OSR bit 15 holds the parity). The
; transmitter waits on the same alternation and discards the pads, so its
; DMA's read-ahead only reaches words this engine has written.
; Each kept channel is pushed in bits 15-8. A frame cut short by a break
; after its first kept channel is finished with zeros (those LEDs off), so
; the transmitter always gets M words a frame.
.trap brk
    pull                        ; OSR = N + M - 1 (bit 15: frame parity)
.wrap_target
idle:
    wait 0 pin 0                ; the line goes low ...
    wait 1 pin 0 timeout        ; ... and stays low past TIMEOUT: a break (trap)
.wrap
brk:
    wait 1 pin 0                ; the mark after the break
    mov x, osr                  ; X = slots left after this one:
    skip !xneg                  ;   N + M - 1 at the start code
    mov x, ~x
slot:
    wait 0 pin 0                ; start bit
    set y, 8        [10]        ; 300 ticks to the middle of bit 0
d0: jmp y--, d0     [31]
    in pins, 1      [6]         ; bit 0, then 200 ticks a bit
    set y, 5
d1: jmp y--, d1     [31]
    in pins, 1      [6]
    set y, 5
d2: jmp y--, d2     [31]
    in pins, 1      [6]
    set y, 5
d3: jmp y--, d3     [31]
    in pins, 1      [6]
    set y, 5
d4: jmp y--, d4     [31]
    in pins, 1      [6]
    set y, 5
d5: jmp y--, d5     [31]
    in pins, 1      [6]
    set y, 5
d6: jmp y--, d6     [31]
    in pins, 1      [6]
    set y, 5
d7: jmp y--, d7     [31]
    in pins, 1      [6]         ; bit 7
    set y, 5
d8: jmp y--, d8     [31]
    jmp pin, stop_ok            ; the first stop bit must be high ...
    jmp short                   ; ... low: this was the next break
stop_ok:
    mov y, crc                  ; M
    skip x>=y                   ; one of the last M slots: keep it
    push
    mov isr, null               ; (drops a skipped slot)
    jmp x--, slot
    jmp pads
short:                          ; a break inside the frame
    mov y, crc
    skip x<y                    ; no channel kept yet: nothing to finish
    jmp brk
    mov isr, null
fill:                           ; X + 1 kept channels missing: zeros
    push
    jmp x--, fill
pads:
    mov isr, ~null              ; all kept: 4 pads, then the flag
    push
    mov isr, ~null
    push
    mov isr, ~null
    push
    mov isr, ~null
    push
    mov x, osr
    mov osr, ~osr
    skip !xneg
    jmp odd
    set flag, 1                 ; (the same tick as `set flag, 2` below)
    jmp idle
odd:
    set flag, 2
    jmp idle
