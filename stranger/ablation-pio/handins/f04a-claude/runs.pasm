; Engine 2: times every run on DATA, removes stuff runs, finds flags.
; Y = P (preset). X counts down once per 3 clocks, so ~X = (count - s) mod 64 and
; bits 5:4 of ~X are the symbol: 1U,2U,3U,4U -> 0,1,2,3.
; ISR != 0: the previous run was a 4U data run (a stuff run or a flag follows).
; Out: pins 1:0 = symbol, pin 3 = 1 for "flag or idle" / 0 for "symbol";
;      event flags 0 (engine 0) and 1 (engine 1) are raised for every event.
; OUT shifts right. JMP_PIN = IN_BASE = pin 8 (DATA).
.program runs
.wrap_target
run:
    mov x, y
    jmp pin, high
low:
    jmp pin, done
    jmp x--, low        [1]
idle:                       ; low for >= 600 samples: reset everybody
    mov isr, null
    set pins, 1         [1]
    set flag, 0
    set flag, 1
    wait 1 pin 0        [31] ; X is 0xFFFF here; the delay stands for the offset s
high:
    jmp x--, high1
high1:
    jmp pin, high       [1]
done:
    mov osr, ~x
    out null, 4
    mov pins, osr           ; the symbol
    out x, 1
    jmp !x, even
    out x, 1
    jmp !x, clear           ; symbol 1, X = 0
    mov x, isr              ; 4U
    mov isr, ~null
    jmp !x, symbol          ; the first 4U: symbol 3
    set pins, 1             ; the second 4U in a row: a flag
    mov isr, null
    jmp emit
even:
    out x, 1
    jmp x--, clear          ; symbol 2, X is now 0
    mov x, isr              ; symbol 0: a stuff run if the last run was 4U
clear:
    mov isr, null
    jmp x--, run            ; drop the stuff run
symbol:
    set pins, 0         [1]
emit:
    set flag, 0
    set flag, 1
.wrap
