; SLE 4442 reader (interface device) on one Chronium engine.
;
; Pins: CLK = pin 9 (side-set), RST = pin 8 (SET_BASE, set_count 1),
;       I/O = pin 0, open drain: PIN_OUT[0] = 0, driven low by pindirs
;       (OUT_BASE 0, OUT_COUNT 1), read by JMP_PIN 0.
; CLKDIV 49: one tick = 50 clocks = 1 us at 50 MHz.
; Every CLK pulse: 10 ticks high, at least 11 ticks low (21 us period, 47.6 kHz).
; I/O and RST changes made while CLK is low happen 5 or 6 ticks after the fall
; and at least 5 ticks before the rise; start/stop edges are 5 ticks after the
; rise and 5 ticks before the fall.
; SHIFT: OUT_RIGHT (LSB first), AUTOPULL, PULL_THRESH 16; IN shifts left.
;
; Host words per message: w0 = cmd | addr << 8, w1 = data.
; ISR holds the plan for the command's tail: 0 = processing mode (clock
; until I/O is released), else X for the outgoing-data loop (pulses - 2).

.side_set 1

; ---- once: reset and answer to reset ----
    set x, 31            side 0 [15]  ; CLK, RST low; I/O released
    set pins, 1          side 0 [5]   ; RST rises (CLK low), 6 us before the rise
    nop                  side 1 [9]   ; the reset CLK pulse: 10 us high
    nop                  side 0 [4]   ; CLK falls
    set pins, 0          side 0 [5]   ; RST falls 5 us after, 6 us before next rise
atr:
    nop                  side 1 [9]   ; 32 ATR pulses
    jmp x--, atr         side 0 [10]

.wrap_target
idle:
    pull block           side 0       ; w0 = cmd | addr << 8
    mov y, osr           side 0
; ---- decode the command (low nibble: 0 main read, 1/4 4-byte read,
;      3/8/9/C processing) ----
    mov osr, y           side 0
    out null, 1          side 0
    out x, 1             side 0       ; cmd bit 1
    jmp !x, chk3         side 0
    jmp isproc           side 0
chk3:
    out null, 1          side 0
    out x, 1             side 0       ; cmd bit 3
    jmp !x, isread       side 0
isproc:
    mov isr, null        side 0       ; plan 0: processing mode
    jmp go               side 0
isread:
    mov osr, y           side 0
    out x, 4             side 0       ; low nibble
    jmp !x, rdmain       side 0
    set x, 31            side 0       ; 0x31 / 0x34: 4 bytes = 32 pulses + 1
    mov isr, x           side 0
    jmp go               side 0
rdmain:                               ; 0x30: n = 256 - addr bytes
    mov osr, ~y          side 0
    out null, 8          side 0       ; low 8 bits of OSR = ~addr = 255 - addr
    mov isr, null        side 0
    in osr, 8            side 0
    set x, 7             side 0
    in x, 3              side 0       ; ISR = 8 (255 - addr) + 7 = 8n - 1
go:
    mov osr, y           side 0       ; w0 again (count 0: autopull brings w1)
    set y, 23            side 0       ; 24 bits
; ---- start condition ----
    nop                  side 1 [4]   ; CLK rises
    mov pindirs, ~null   side 1 [4]   ; I/O falls 5 us after the rise
    nop                  side 0 [4]   ; CLK falls
bits:
    out x, 1             side 0       ; next bit, LSB first (autopull w1 at bit 17)
    mov pindirs, ~x      side 0 [4]   ; I/O = bit (6 us after the fall)
    nop                  side 1 [9]   ; card samples on the rise
    jmp y--, bits        side 0 [4]
; ---- stop condition ----
    mov pindirs, ~null   side 0 [5]   ; I/O low while CLK is low
    nop                  side 1 [4]   ; CLK rises
    mov pindirs, null    side 1 [4]   ; I/O released 5 us after the rise
    mov x, isr           side 0       ; CLK falls: card starts output/processing
    jmp !x, proc         side 0 [3]
; ---- outgoing data mode: 8n + 1 pulses ----
rd:
    nop                  side 0 [5]
    nop                  side 1 [9]
    jmp x--, rd          side 0 [4]
    nop                  side 0 [5]   ; the extra pulse returns I/O high
    nop                  side 1 [9]
    jmp idle             side 0 [10]
; ---- processing mode: clock until the card releases I/O ----
proc:
    jmp pin, idle        side 0 [5]   ; I/O high: done (CLK low)
    nop                  side 1 [9]
    nop                  side 0 [3]
    jmp proc             side 0
.wrap
