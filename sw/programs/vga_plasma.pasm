.program vga_plasma
; A moving 64-colour pattern for vga_sync, made by two engines running this
; program: one drives the three high colour bits, the other the three low
; ones. No packet RAM is used.
;
; CLKDIV = 0: a pixel is 4 clocks (2 screen pixels), so 320 pixels a line.
; Config: out_base = set_base = R1 (high bits) or R0 (low bits),
;   out_count = set_count = 3.
; Host: X = C, Y = 0, CRC = S (see below). The engine that starts on LINE2
;   (one vga_sync tick earlier) runs this program with START 2, LEAD 16.
;
; For each line: X = P, then every pixel shows X's top 3 bits (bit-reversed
; onto the wires: bit 15 on R) and adds Y to X. After the line, P += Y and
; Y += C. At the start of each frame (FRAME set) Y goes back to S, so every
; frame is the same pattern with its colours moved on by the sum of the
; frame's Y values; P carries on from frame to frame. The pixel loop is 4
; ticks: it ends when vga_sync raises END, 3 pixels before the line's end.
.define START 0
.define LEAD 0
.define END 3
.define FRAME 4

    mov osr, x                  ; OSR keeps C, X becomes the pixel counter
line:
    wait 1 flag START   [LEAD]
    skip !flag FRAME    [24]    ; a new frame ...
    mov y, crc          [19]    ; ... starts from Y = S
    mov x, isr
.wrap_target
    mov pins, ::x               ; pixel: X's top 3 bits
    mov x, x + y
    skip !flag END
    jmp last
.wrap
last:
    mov pins, ::x               ; the last 3 pixels, at the same pace
    mov x, x + y        [2]
    mov pins, ::x
    mov x, x + y        [2]
    mov pins, ::x
    mov x, x + y        [2]
    set pins, 0                 ; black outside the visible area
    mov x, isr
    mov x, x + y                ; P += Y
    mov isr, x
    mov y, y + osr              ; Y += C
    jmp line
