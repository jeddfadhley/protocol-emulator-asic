.program line_branchy
; NOT a shipped program. One line of 128 picture pixels, sent the way uart_tx_branchy sends bits: test each one, then branch.
; Used only by docs/site/how/make_extra.py for the bending picture on the Why page. 10 ticks for a dark pixel, 11 for a bright one.
; Config: set_base = the pixel pin, set_count = 1, autopull at 16, most significant bit first; X = 127. One sync: the start.
pixel:
    out y, 1                ; take the next pixel
    jmp !y, dark            ; branch on the data
    set pins, 1      [6]
    jmp next
dark:
    set pins, 0      [6]
next:
    jmp x--, pixel
    set pins, 0
end:
    jmp end
