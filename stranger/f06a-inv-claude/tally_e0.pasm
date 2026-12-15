; TALLY receiver, engine 0: the front end.
; Times every CLK edge, checks the CLK windows, counts the pulses of each
; burst and hands the burst to engine 1 through the event flags:
;   flag 0 = d (DAT at the burst's first rise)
;   flag 1, 2 = (n - 1) bit 0, bit 1      flag 3 = n is 5
;   flag 4 = message boundary (CLK low >= 600)
;   flag 5 = timing error
;   flag 7 = strobe: the flags above describe one event
;
; Config: CLKDIV 0, IN_BASE 9 (pin 15 = gpio 8 = ui_in[0] = CLK,
; pins bit 0 = gpio 9 = ui_in[1] = DAT), TIMEOUT 50, TRAP = trap,
; CRC (V) = -38, CRC_X (H) = -158, never fed (used as two constants),
; X = 81 and Y = 0 preset by the host.
;
; Every CLK edge is taken by a WAIT that is already waiting, so the
; WAIT completes 2 clocks after the edge's sample index. The prologue
;   mov x, ~osr / mov x, x + time / mov osr, time
; runs at w+1..w+3 after each such WAIT, so X = D - 2, where D is the
; edge-index difference to the previous CLK edge.
.program tally_e0
.trap trap

init:
    mov isr, x               ; ISR = 81, the width of the 160..240 window
                             ; (X != 0 and Y = 0 here: this falls through
                             ; the trap handler into one harmless boundary)
trap:
    jmp y--, gapwait         ; long gap, not yet at 600: keep waiting
    jmp !x, burst_end        ; X = 0: no rise by fall+60, the burst is over
boundary:                    ; no rise through fall+599
    set flag, 4
    set flag, 7
idle:
    wait 1 pin 15            ; first rise of a group (no timeout)
    nop [1]
    mov osr, time            ; timestamp at w+3, as in every prologue
newburst:
    mov x, pins
    skip !xodd
    set flag, 0              ; d = DAT at the first rise
fallwait:
    wait 0 pin 15
    mov x, ~osr
    mov x, x + time
    mov osr, time
    mov x, x + crc           ; X = D - 40
    set y, 21
    skip x<y
    jmp err                  ; CLK high not 40..60
    set y, 0                 ; trap context: inside a burst
    set x, 0
    wait 1 pin 15 timeout    ; first evaluation sees fall+10; traps after fall+60
    mov x, ~osr
    mov x, x + time
    mov osr, time
    mov x, x + crc           ; X = D - 40
    set y, 21
    skip x<y
    jmp err                  ; CLK low inside a burst shorter than 40
    skip !flag 3             ; count this pulse in flags 1-3
    jmp err                  ; a sixth pulse
    skip flag 1
    jmp inc1
    clr flag, 1
    skip flag 2
    jmp inc2
    clr flag, 2
    set flag, 3
    jmp fallwait
inc1:
    set flag, 1
    jmp fallwait
inc2:
    set flag, 2
    jmp fallwait

burst_end:
    set flag, 7 [15]         ; hand the burst over; the delay places the
resync:                      ; tenth gap wait's last sample at fall+599
    set y, 9
    set x, 1
gapwait:
    wait 1 pin 15 timeout
    mov x, ~osr
    mov x, x + time
    mov osr, time
    mov crc, crc swap
    mov x, x + crc           ; X = D - 160
    mov crc, crc swap
    mov y, isr
    skip x<y
    jmp err                  ; gap not 160..240 (and below 600)
    jmp newburst

err:
    set flag, 5
    set flag, 7
    wait 0 pin 15
    jmp resync               ; nothing counts until CLK is low for 600
