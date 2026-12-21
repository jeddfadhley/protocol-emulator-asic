.program frame
; Engine 0. Start before the first A burst. X counts nibbles
; remaining, OSR counts byte bits, ISR assembles two bytes.
    ljmp idle

; A1: 1 edge(s) so far. The watchdog gives
; the next edge at least 160 clocks to arrive.
a1:
    set y, 31
poll_a1:
    skip !flag 0
    jmp more_a1
    skip !flag 1
    jmp digit_a1
    jmp y--, poll_a1
    ljmp abort
more_a1:
    clr flag, 0
    ljmp a2
digit_a1:
    clr flag, 1
    set y, 0
    in y, 2
    clr flag, 4
    clr flag, 5
    set flag, 6
    out null, 2
    ljmp b1

; B1: 1 edge(s) so far. The watchdog gives
; the next edge at least 160 clocks to arrive.
b1:
    set y, 31
poll_b1:
    skip !flag 1
    jmp more_b1
    skip !flag 0
    jmp digit_b1
    jmp y--, poll_b1
    ljmp abort
more_b1:
    clr flag, 1
    ljmp b2
digit_b1:
    clr flag, 0
    set y, 0
    in y, 2
    clr flag, 4
    clr flag, 5
    set flag, 6
    out null, 2
    ljmp nibble

nibble:
    jmp x--, length_ok
    ljmp drain       ; 32nd nibble
length_ok:
    jmp !osre, a1
    ljmp pair

; Page alignment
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
    nop
    nop
; Page 1
; A2: 2 edge(s) so far. The watchdog gives
; the next edge at least 160 clocks to arrive.
a2:
    set y, 31
poll_a2:
    skip !flag 0
    jmp more_a2
    skip !flag 1
    jmp digit_a2
    jmp y--, poll_a2
    ljmp abort
more_a2:
    clr flag, 0
    ljmp a3
digit_a2:
    clr flag, 1
    set y, 1
    in y, 2
    clr flag, 4
    set flag, 5
    set flag, 6
    out null, 2
    ljmp b1

; B2: 2 edge(s) so far. The watchdog gives
; the next edge at least 160 clocks to arrive.
b2:
    set y, 31
poll_b2:
    skip !flag 1
    jmp more_b2
    skip !flag 0
    jmp digit_b2
    jmp y--, poll_b2
    ljmp abort
more_b2:
    clr flag, 1
    ljmp b3
digit_b2:
    clr flag, 0
    set y, 1
    in y, 2
    clr flag, 4
    set flag, 5
    set flag, 6
    out null, 2
    ljmp nibble

; Page alignment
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
; Page 2
; A3: 3 edge(s) so far. The watchdog gives
; the next edge at least 160 clocks to arrive.
a3:
    set y, 31
poll_a3:
    skip !flag 0
    jmp more_a3
    skip !flag 1
    jmp digit_a3
    jmp y--, poll_a3
    ljmp abort
more_a3:
    clr flag, 0
    ljmp a4
digit_a3:
    clr flag, 1
    set y, 2
    in y, 2
    set flag, 4
    clr flag, 5
    set flag, 6
    out null, 2
    ljmp b1

; B3: 3 edge(s) so far. The watchdog gives
; the next edge at least 160 clocks to arrive.
b3:
    set y, 31
poll_b3:
    skip !flag 1
    jmp more_b3
    skip !flag 0
    jmp digit_b3
    jmp y--, poll_b3
    ljmp abort
more_b3:
    clr flag, 1
    ljmp b4
digit_b3:
    clr flag, 0
    set y, 2
    in y, 2
    set flag, 4
    clr flag, 5
    set flag, 6
    out null, 2
    ljmp nibble

; Page alignment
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
; Page 3
; A4: 4 edge(s) so far. The watchdog gives
; the next edge at least 160 clocks to arrive.
a4:
    set y, 31
poll_a4:
    skip !flag 0
    jmp more_a4
    skip !flag 1
    jmp digit_a4
    jmp y--, poll_a4
    ljmp abort
more_a4:
    clr flag, 0
    ljmp a5
digit_a4:
    clr flag, 1
    set y, 3
    in y, 2
    set flag, 4
    set flag, 5
    set flag, 6
    out null, 2
    ljmp b1

; B4: 4 edge(s) so far. The watchdog gives
; the next edge at least 160 clocks to arrive.
b4:
    set y, 31
poll_b4:
    skip !flag 1
    jmp more_b4
    skip !flag 0
    jmp digit_b4
    jmp y--, poll_b4
    ljmp abort
more_b4:
    clr flag, 1
    ljmp drain
digit_b4:
    clr flag, 0
    set y, 3
    in y, 2
    set flag, 4
    set flag, 5
    set flag, 6
    out null, 2
    ljmp nibble

; Page alignment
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
; Page 4
; The first end burst must be A. Check that it ends low.
a5:
    set y, 31
poll_a5:
    skip !flag 0
    jmp a6
    skip !flag 1
    jmp last_b
    jmp y--, poll_a5
    ljmp abort
a6:
    clr flag, 0
    set y, 31
poll_a6:
    skip !flag 0
    jmp extra_a
    skip !flag 1
    jmp last_b
    jmp y--, poll_a6
    ljmp abort
extra_a:
    ljmp drain

last_b:
    clr flag, 1
    mov osr, x
    mov x, pins
    skip !xodd
    jmp extra_a
; Save 6 minus the count in X. At five and six sample the
; actual B level before waiting for silence or another edge.
    set x, 5
b_end:
    set y, 1
    skip x<y
    jmp one_or_more
    jmp pin, last_high
    jmp last_low
one_or_more:
    jmp x!=y, last_high
    jmp pin, last_high
last_low:
; A 151..499 gap may have arrived just before the watchdog
; expired. Never join these fragments into a valid frame.
    skip !flag 2
    jmp extra_a
    set y, 31
poll_low:
    skip !flag 0
    jmp more_low
    skip !flag 1
    jmp more_low
    jmp y--, poll_low
    ljmp finish
more_low:
    skip !flag 2
    jmp split
    jmp extra_b
split:
    ljmp finish
last_high:
    set y, 31
poll_high:
    skip !flag 0
    jmp extra_a
    skip !flag 1
    jmp extra_b
    jmp y--, poll_high
    ljmp abort
extra_b:
    skip !flag 0
    jmp extra_a
    clr flag, 1
    jmp x--, b_end
    jmp extra_a

; Page alignment
    nop
    nop
    nop
    nop
; Page 5
; Each byte triggers this path. X bit 1 distinguishes high
; and low bytes. Quote FF early to avoid a double FIFO push
; just before a possible run of zero bytes.
pair:
    mov osr, x
    out null, 1
    out y, 1
    jmp !y, low_byte
    mov osr, ~isr
    out y, 8
    jmp !y, escape
next_byte:
    mov osr, null
    ljmp a1
escape:
    set y, 1
    mov isr, ~y     ; FFFE: next pair has high byte FF
    push
    mov isr, y      ; use 01 as placeholder, away from markers
    jmp next_byte
low_byte:
    mov y, isr
    jmp !y, zeros
emit:
    push
    jmp next_byte
zeros:
    mov isr, ~null  ; FFFF carries two zero bytes
    jmp emit

; X saved in OSR at start of last B burst. An odd number
; of nibbles, at least three, leaves X even and below 30.
finish:
    set flag, 7
    wait 0 flag 7
    skip flag 4
    jmp invalid
    skip !flag 3
    jmp invalid
    mov x, osr
    set y, 30
    skip x<y
    jmp invalid
    skip !xodd
    jmp invalid
    out null, 1
    out x, 1         ; bit 1 of remaining nibbles
    jmp !x, complete
    set y, 3         ; FFFC: C alone still in ISR. Discard C.
    jmp report
complete:
    set y, 2         ; FFFD: last pair includes C
    jmp report
invalid:
    set y, 4         ; FFFB: discard the incomplete record
report:
    mov isr, ~y
    push
    clr flag, 3
    ljmp quiet

; Page alignment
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
    nop
    nop
    nop
    nop
; Page 6
; Discard until a full quiet window. Don't let a malformed
; burst start a fresh record in the middle of a frame.
drain:
    clr flag, 0
    clr flag, 1
    clr flag, 2
    set y, 31
flush:
    skip !flag 0
    jmp drain
    skip !flag 1
    jmp drain
    jmp y--, flush
abort:
    set flag, 7
    wait 0 flag 7
    ljmp invalid

; After another 384 clocks, ignore the next TIME difference.
; This includes initial idle and avoids ambiguity after wraps.
quiet:
    set y, 31
delay1:
    skip !flag 0
    jmp first
    skip !flag 1
    jmp wrong
    jmp y--, delay1 [1]
    set y, 31
delay2:
    skip !flag 0
    jmp first
    skip !flag 1
    jmp wrong
    jmp y--, delay2 [1]
idle:
    set flag, 3
wait_first:
    skip !flag 0
    jmp first
    skip !flag 1
    jmp wrong
    jmp wait_first
first:
    clr flag, 3
    clr flag, 0
    skip !flag 2
    jmp wrong
    set x, 31
    mov osr, null
    out null, 4      ; implicit top nibble of T
    mov isr, null
    ljmp a1
wrong:
    jmp drain

