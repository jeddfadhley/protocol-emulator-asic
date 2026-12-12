; RC-5 (extended, RC-5X) receiver for Chronium, engine 0.
;
; Host configuration (handin.py):
;   CLKDIV 49           -> one tick = 50 clocks = 1 us at 50 MHz
;   IN_BASE 8, JMP_PIN 8 -> ui_in[0] (active low IR module output)
;   Y = 1300            short/long run threshold in ticks (us):
;                        short runs 650..1162 us, long runs 1450..2140 us
;   PULL_THRESH 12      OSR count used as the 12-bit loop counter
;   TIMEOUT 3000        a run of 3 ms means "line idle" (trap)
;   X = 1               "idle already seen" at start
;   RX DMA channel 0 drains the RX FIFO into packet RAM.
;
; Decoding: each frame starts with the falling edge in the middle of S1.
; From a mid-bit edge, a long run lands on the next mid-bit edge; a short
; run lands on a bit boundary and must be followed by another short run to
; the next mid-bit edge. After a mid-bit edge the pin level is the second
; half of the bit: low means bit 1, high means bit 0.
;
; Pushed word (13 bits): [12] command bit 6 (= raw level after S2's mid
; edge = not S2), [11] T, [10:6] A4..A0, [5:0] C5..C0.

.program rc5_rx
.trap trap

fall:                           ; entry point (PC 0 after restart; X = 1 from the host)
    wait 0 pin 0 timeout        ; falling edge (or 3 ms high -> trap)
    jmp !x, error               ; fell before 3 ms of idle: mid-frame, ignore
    ; ---- mid S1: frame start ----
    mov x, ~time
    mov isr, null               ; clear any partial word (count 0)
    mov osr, null               ; bit counter: OSR count 0
    ; ---- S2 ----
s2:
    wait any edge 0 timeout
    mov x, x + time             ; X = run length - 1 (ticks)
    skip x<y
    jmp s2_mid                  ; long run: now at mid of S2
    mov x, ~time
    wait any edge 0 timeout
    mov x, x + time
    skip x<y
    jmp error                   ; short then long: not bi-phase
s2_mid:
    mov x, ~time
    in pins, 1                  ; raw level = 1 - S2 = command bit 6
    ; ---- T, A4..A0, C5..C0: 12 bits ----
bits:
    wait any edge 0 timeout
    mov x, x + time
    skip x<y
    jmp b_mid
    mov x, ~time
    wait any edge 0 timeout
    mov x, x + time
    skip x<y
    jmp error
b_mid:
    mov x, ~pins                ; bit 0 = inverted level = the bit
    in x, 1
    mov x, ~time
    out null, 1
    jmp !osre, bits             ; fewer than 12 bits so far
    push block                  ; 13-bit frame word to the RX FIFO (DMA drains it)
    jmp error                   ; wait for the line to go idle again
error:
    set x, 0                    ; no idle seen yet: a falling edge is not a start
    wait 1 pin 0                ; line high
    jmp fall
trap:                           ; a wait ran 3 ms: the line is idle
    set x, 1                    ; one instruction, then .wrap to fall at no cost,
.wrap                           ; so a fall during the trap is not missed
