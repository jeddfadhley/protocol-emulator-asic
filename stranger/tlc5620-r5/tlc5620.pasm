; TLC5620 serial write, controller side. Engine 0, CLKDIV 3 (1 tick = 4 clocks = 80 ns).
; side-set (1 bit) = CLK (pin 8); OUT pins (1 bit) = DATA (pin 9);
; SET pins (2 bits) = LOAD (pin 10), LDAC (pin 11): 0b01 = LOAD high, LDAC low.
; Host pushes three words per message: dac (0-3), rng (0-1), value (0-255).
; PULL_THRESH = 16, no autopull: the OSR count tells when a field is done.
; One bit = 15 ticks (1200 ns): CLK high 8 ticks with DATA set at its rising
; edge (setup 640 ns), CLK low 7 ticks (DATA held 560 ns after the fall).
.side_set 1
.wrap_target
    pull block          side 0          ; word 1: dac
    out null, 14        side 0          ; keep the 2 address bits (A1 A0)
abit:
    out pins, 1         side 1 [7]      ; DATA = next bit, CLK rises
    jmp !osre, abit     side 0 [6]      ; CLK falls: bit taken
    pull block          side 0          ; word 2: rng
    out null, 15        side 0
    out pins, 1         side 1 [7]      ; DATA = RNG, CLK rises
    nop                 side 0 [6]      ; CLK falls
    pull block          side 0          ; word 3: value
    out null, 8         side 0          ; keep D7..D0
dbit:
    out pins, 1         side 1 [7]
    jmp !osre, dbit     side 0 [6]
    set pins, 0b00      side 0 [15]     ; LOAD falls (28 clocks after the last CLK fall), low 16 ticks = 1280 ns
    set pins, 0b01      side 0 [3]      ; LOAD rises; idle: LOAD high, LDAC low, CLK low
.wrap
