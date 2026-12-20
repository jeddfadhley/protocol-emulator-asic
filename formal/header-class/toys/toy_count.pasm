.program toy_count
; A toy for testing the harness before the note is sealed: a count word, then payload bits.
.wrap_target
    pull                ; the header: bits - 1
    out x, 16
bit:
    out pins, 1 [1]
    jmp x--, bit
    set pins, 0
.wrap
