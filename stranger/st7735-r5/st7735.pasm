; ST7735 4-line serial write (SPI mode 0, MSB first), Chronium engine 0, CLKDIV 0.
; Pins: side-set base 8, 2 bits: bit0 = CSX (pin 8), bit1 = SCL (pin 9)
;       out base 10 (SDA), 1 bit;  set base 11 (D/CX), 1 bit.
; Side values: 1 = CSX high/SCL low (idle), 0 = CSX low/SCL low, 2 = CSX low/SCL high.
; Host words: header = cmd << 8 | number of parameter bytes,
;             then the parameter bytes two per word, high byte first (last word
;             padded with 0 when the count is odd).
; Autopull at 16 bits feeds the parameter words; the header is pulled explicitly.
; One bit = 4 ticks = 80 ns (12.5 MHz SCL): SCL low 2 ticks (SDA changes at its
; start), high 2 ticks.
.side_set 2
.wrap_target
start:
    pull block          side 1      ; idle: CSX high, SCL low; wait for a header
    set pins, 0         side 1      ; D/CX = 0 (command) while CSX is high
    set x, 7            side 0      ; CSX falls
cmdbit:
    out pins, 1         side 0 [1]  ; SDA = next bit, SCL low
    jmp x--, cmdbit     side 2 [1]  ; SCL high (display samples on this rise)
    out y, 8            side 0      ; SCL falls; y = number of parameter bytes
    set pins, 1         side 0      ; D/CX = 1 (parameters), after the fall
next:
    jmp y--, dobyte     side 0
    jmp start           side 1      ; CSX rises: end of this message
dobyte:
    set x, 7            side 0
databit:
    out pins, 1         side 0 [1]  ; autopull refills the OSR here
    jmp x--, databit    side 2 [1]
    jmp next            side 0      ; SCL falls
.wrap
