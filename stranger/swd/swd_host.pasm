.program swd_host
; ARM Serial Wire Debug controller (host side), one transaction per header.
;
; Pins: SWDIO = pin 0 (out_base = set_base = in_base = 0, set_count 1,
; out_count 1, a GPIO with pull-up: released = 1), SWCLK = side-set pin 8.
; SHIFT: out_right, in_right, autopull + autopush at 16, CRC_OUT,
; CRCPOLY = 0x8000 (a 1-bit CRC is the parity of the bits sent with
; `out pins, 1`). One half SWCLK period = 2 ticks (some are longer).
;
; Host -> engine: header word, bits [3:0] = APnDP, RnW, A2, A3 (bit 0
; sent first); for a write, then data[15:0] and data[31:16].
; Engine -> host: after each ACK, a word with bits 12-14 = ACK (OK = 1,
; WAIT = 2, FAULT = 4) and bit 15 = RnW. After an OK read: data[15:0],
; data[31:16], then a word whose bit 15 is the parity bit received.
; A WAIT is retried by the firmware (the request is sent again); any other
; ACK other than OK ends the transaction (a write's data words are dropped).
;
; Edges are numbered as in the sigrok decoder: Rn / Fn = n-th rise / fall
; of the transaction. The controller changes SWDIO while SWCLK is low; the
; target (attempt.py) changes it just after a rise.
.side_set 1
.wrap_target
start:
    pull block          side 0          ; header
    mov y, osr          side 0          ; Y = header (for WAIT retries)
retry:
    mov osr, y          side 0
    mov crc, null       side 0          ; parity accumulator = 0
    set pindirs, 1      side 0          ; drive SWDIO
    set pins, 1         side 0 [1]      ; start bit
    nop                 side 1 [1]      ; R1
    out pins, 1         side 0 [1]      ; APnDP
    mov x, osr          side 1 [1]      ; R2   X[0] = RnW
    out pins, 1         side 0 [1]      ; RnW
    nop                 side 1 [1]      ; R3
    out pins, 1         side 0 [1]      ; A2
    nop                 side 1 [1]      ; R4
    out pins, 1         side 0 [1]      ; A3
    mov osr, ::crc      side 1 [1]      ; R5   parity (CRC bit 15) to OSR bit 0
    out pins, 1         side 0 [1]      ; parity
    mov crc, y          side 1 [1]      ; R6   keep the header in CRC, Y is needed below
    set pins, 0         side 0 [1]      ; stop
    nop                 side 1 [1]      ; R7
    set pins, 1         side 0 [1]      ; park
    nop                 side 1 [1]      ; R8
    set pindirs, 0      side 0 [1]      ; F8   turnaround: release SWDIO
    nop                 side 1 [1]      ; R9   target drives ACK bit 0
    in pins, 1          side 0 [1]      ; F9
    nop                 side 1 [1]      ; R10
    in pins, 1          side 0 [1]      ; F10
    nop                 side 1 [1]      ; R11
    in pins, 1          side 0 [1]      ; F11
    in x, 1             side 1          ; R12  ISR[15:12] = RnW, ack2, ack1, ack0
    mov x, ::isr        side 1          ; X = RnW | ack2<<1 | ack1<<2 | ack0<<3
    push                side 1          ; ACK word to the host
    set y, 9            side 1          ; OK read
    jmp x!=y, notrd     side 1
    set y, 31           side 1
rloop:                                  ; target drives bit k at R(12+k)
    in pins, 1          side 0 [1]      ; F(12+k): sample (autopush at 16, 32)
    jmp y--, rloop      side 1 [1]      ; R(13+k)
    in pins, 1          side 0 [1]      ; F44  parity
    push                side 1 [1]      ; R45  turnaround (target releases)
    jmp start           side 0
notrd:
    set y, 8            side 1          ; OK write
    jmp x!=y, notok     side 1
    pull block          side 0          ; F12  data[15:0]
    mov crc, null       side 0
    set pindirs, 1      side 0          ; drive SWDIO again
    set y, 31           side 0 [1]
    nop                 side 1 [1]      ; R13
wloop:
    out pins, 1         side 0 [1]      ; data bit k (autopull data[31:16] at k = 16)
    jmp y--, wloop      side 1 [1]      ; R(14+k)
    mov osr, ::crc      side 0
    out pins, 1         side 0          ; parity
    nop                 side 1 [1]      ; R46
.wrap
notok:
    set y, 4            side 1          ; WAIT, write
    skip x!=y           side 1
    jmp again           side 1
    set y, 5            side 1          ; WAIT, read
    skip x!=y           side 1
    jmp again           side 1
    skip xodd           side 0          ; FAULT / no reply: a write drops its data
    pull block          side 0
    skip xodd           side 0
    pull block          side 0
    jmp start           side 0
again:
    mov y, crc          side 0          ; F12  header back; the retry starts at R13
    jmp retry           side 0
