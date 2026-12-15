; TRITOGGLE sender, engine 0 (the computer). CLKDIV 0: 1 tick = 1 sample.
; It drives no pin. It asks engine 1 (wire P) and engine 2 (wire Q) to toggle:
;   flag 0 = toggle P, raised 3 ticks before the event's flag-1 slot
;   flag 1 = toggle Q, raised at the event's slot F
;   flag 4 / flag 5 = homing: toggle P / Q only if that wire is at 1
; Both wires change on the same clock (F + 2), so a B event has both edges
; in one sample.
; Config: autopull, pull_thresh 16, MSB first, CRC_OUT, CRCPOLY 0x3100.
; FIFO: header word n (bytes), then the data, two bytes per word, MSB first.
; Y = message+CRC bits still to read (8n + 8); at Y == 8 the OSR is
; reloaded with the CRC, whose low bits are 0 (they give the padding).

; ---------------- page 0 ----------------
init:
    pull block              ; header: n
    mov crc, null           ; CRC-8 init 0
    out y, 16               ; Y = n, OSR now empty -> next OUT autopulls data
    mov isr, y
    in null, 3              ; ISR = 8n
    mov y, isr
    set x, 8
    mov y, y + x            ; Y = 8n + 8
group:
    mov isr, null
    set x, 8                ; bit 1 of the group
    skip x!=y
    mov osr, crc            ; message bits done: send the CRC next
    out x, 1                ; also feeds the CRC (only data bits matter)
    in x, 1
    jmp y--, b2
b2: set x, 8                ; bit 2
    skip x!=y
    mov osr, crc
    out x, 1
    in x, 1
    jmp y--, b3
b3: set x, 8                ; bit 3
    skip x!=y
    mov osr, crc
    out x, 1
    in x, 1
    jmp y--, b4
b4: in null, 1              ; ISR = 2v
    page 1
    mov pc, isr             ; -> table in page 1, word 2v

; end mark (B,B), homing, silence. Entered 46 ticks after the last F.
done:
    nop [25]
    set flag, 0 [2]
    set flag, 1 [31]         ; F = last + 75: end mark, first B
    nop [31]
    nop [7]
    set flag, 0 [2]
    set flag, 1 [31]         ; F = last + 150: end mark, second B
    nop [31]
    nop [7]
    set flag, 4 [2]          ; homing: only wires at 1 react
    set flag, 5 [3]          ; F = last + 225
    clr flag, 4
    clr flag, 5
    set x, 31
sil:
    jmp x--, sil [31]       ; 1024 ticks of silence
    nop [31]
    nop [31]
    nop [31]
    nop [31]
    jmp init
    ; padding: page 0 is filled so that the table starts at word 64
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop

; ---------------- page 1 ----------------
; table: v -> X = m1 | m2 << 2, masks P = 1, Q = 2, B = 3
    set x, 5                ; v=0 (P,P)
    jmp common
    set x, 9                ; v=1 (P,Q)
    jmp common
    set x, 13               ; v=2 (P,B)
    jmp common
    set x, 6                ; v=3 (Q,P)
    jmp common
    set x, 10               ; v=4 (Q,Q)
    jmp common
    set x, 14               ; v=5 (Q,B)
    jmp common
    set x, 7                ; v=6 (B,P)
    jmp common
    set x, 11               ; v=7 (B,Q)
    jmp common
common:
    mov x, ::x              ; bit 15 = m1.P, 14 = m1.Q, 13 = m2.P, 12 = m2.Q
    skip !xneg
    set flag, 0
    mov x, x + x
    skip !xneg
    set flag, 1 [31]         ; F1
    nop [6]
    mov x, x + x [31]
    skip !xneg
    set flag, 0
    mov x, x + x
    skip !xneg
    set flag, 1 [31]         ; F2 = F1 + 75
    mov x, y [8]
    jmp x--, c1             ; X = Y - 1: negative once every bit is out
c1: skip !xneg
    jmp todone
    ljmp group              ; next F1 = F2 + 75
todone:
    ljmp done
