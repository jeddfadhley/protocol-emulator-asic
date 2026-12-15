; ST7735 4-wire SPI controller (mode 0, MSB first, CS# active low, DC line)
; side-set bit 0 = CLK (pin SIDE_BASE), bit 1 = CS# (pin SIDE_BASE + 1)
; OUT_BASE = MOSI, SET_BASE = DC (SET_COUNT = 1), shift left (MSB first).
; Each TX FIFO word: bit 15 = DC (0 command, 1 data), bits 14..7 = byte,
; bit 6 = 1 if another byte follows in the same CS# low transaction.
.program st7735_tx
.side_set 2
.wrap_target
idle:
    pull block          side 2      ; CS# high, CLK low while idle
byte:
    out x, 1            side 0      ; DC bit; CS# low
    set pins, 0         side 0
    skip !xodd          side 0
    set pins, 1         side 0      ; DC = 1 for data
    set y, 7            side 0
bit:
    out pins, 1         side 0  [1] ; MOSI changes while CLK low (falling edge)
    jmp y--, bit        side 1  [1] ; CLK high: device samples
    out x, 1            side 0      ; more flag (CLK falls: last bit taken, DC still valid)
    jmp !x, idle        side 0
    pull block          side 0      ; next byte, CS# stays low
    jmp byte            side 0
.wrap
