.program stepper
; Step/dir stepper-motor controller. Each move is two TX FIFO words:
;   word A: bit 0 = direction (1 = forward), bits 15:1 = steps - 1
;   word B: H, the half-period: each step is high H+3 ticks and low H+3
;           ticks (+1 for the loop jump), so 2H+7 ticks from rising edge to
;           rising edge inside a move; 4 more ticks after a move's last step
;           (pull, out, out, pull) if the next move's words are queued.
; Config: set_base = STEP pin, set_count = 1; out_base = DIR pin,
;         out_count = 1, out_right. STEP idles low.
.wrap_target
    pull                ; word A
    out pins, 1         ; DIR (stable well before the next rising STEP edge)
    out x, 15           ; X = steps - 1
    pull                ; word B stays in the OSR for the whole move
step:
    set pins, 1         ; STEP rising edge
    mov y, osr
hi: jmp y--, hi         ; H+1 ticks
    set pins, 0         ; STEP falling edge
    mov y, osr
lo: jmp y--, lo         ; H+1 ticks
    jmp x--, step
.wrap
