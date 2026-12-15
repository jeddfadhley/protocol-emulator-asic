; Engine 0, one tick per sample. X initially -41, CRC holds -48.
; Flag 4 strobes a word to engine 1. Bits 0..3 are one-hot classes,
; bit 5 marks idle. No class and no idle means bad timing.
.program runs
.trap long_run

    mov isr, x
    skip !pin
    set flag, 7                 ; capture started high
    jmp start

; E is the clock that first sees the current level. For a low run,
; trap after seeing samples E through E+593. Post a provisional idle
; indication and check through E+599. Engine 2 catches any briefer
; pulse in this interval. The first legal rise is E+600.
long_run:
    jmp pin, long_high          ; +594: high too long or low too short
    skip flag 6                 ; guard saw a glitch during edge processing
    jmp !y, fall594             ; last sample high, fell at exactly +594
    set flag, 5
    set flag, 4
    jmp pin, short_gap          ; +599
start:
    wait 1 pin 0
    nop
    mov osr, ~time              ; +2
    jmp clear [27]              ; next instruction at +31

short_gap:
    clr flag, 5                 ; +600: rescind before resync checks it
    set flag, 6                 ; +601: frame checks this at +602
long_high:
    ; Engine 1's watchdog handles a high that never ends.
    wait 0 pin 0
    set flag, 7
    mov osr, ~time
    jmp invalid [15]            ; no class on this event
fall594:
    mov osr, ~time              ; +3, this frame is already invalid
    set flag, 7
    jmp invalid [13]            ; keep the next idle test aligned

.wrap_target
edge:
    mov x, x + time             ; +1: ~(previous E + 2) + (E + 1) = n - 2
    mov osr, ~time              ; +2: save next reference
    mov x, x + isr              ; n - 43, unsigned (underflow fails)
    set y, 15
    skip x>=y
    set flag, 0                 ; 43..57

    mov x, x + crc              ; n - 91
    set y, 19
    skip x>=y
    set flag, 1                 ; 91..109

    mov x, x + crc              ; n - 139
    set y, 23
    skip x>=y
    set flag, 2                 ; 139..161

    mov x, x + crc              ; n - 187
    set y, 27
    skip x>=y
    set flag, 3                 ; 187..213
invalid:
    set flag, 4 [11]            ; +19, sampled by engine 1 at +20
clear:
    clr flag, 0                 ; +31
    clr flag, 1
    clr flag, 2
    clr flag, 3
    clr flag, 5
    mov x, osr
    set y, 0
    skip pin
    set y, 1                    ; remember low for the trap
    wait any edge 0 timeout     ; +40, timeout = 553
.wrap
