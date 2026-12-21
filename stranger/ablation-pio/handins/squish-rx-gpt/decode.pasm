.program decode
; X = 16 - length, Y = (16 - previous length) mod 8.
; Y = 0 expects a reference or snap.
start:
    set y, 0
next:
    wait 1 flag 0         ; +19 relative to the synchronized flip
    set x, 8
    jmp pin, high [19]    ; +21, pick polarity
low:
    jmp pin, got          ; +41, 46, ..., 81
    jmp x--, low [3]
    jmp end
high:
    jmp pin, still        ; same sample times as low
    jmp got
still:
    jmp x--, high [3]
end:
    jmp !y, error         ; isolated flip or missing final snap
    mov isr, ~null
    push                  ; 0xffff delimits a message
    jmp start
got:
    mov osr, x            ; preserve length across comparison
    jmp !y, ref
    jmp y--, compare      ; decrement even on a fall-through
compare:
    jmp x!=y, zero        ; X = old Y - 1 means longer
    mov y, ~null
    in y, 1               ; autopush after eight bits
    jmp save
zero:
    jmp x--, again
again:
    jmp x--, test
test:
    jmp x!=y, error       ; shorter requires X - 2 = old Y - 1
    in null, 1
save:
    out y, 3              ; walls 8 and 16 both map to zero
    jmp next
ref:
    set y, 4              ; reference and snap both require 12
    jmp x!=y, error
    jmp next
error:
    set flag, 7
    jmp error
