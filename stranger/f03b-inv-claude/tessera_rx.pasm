; TESSERA receiver (task f03b), engine 0, CLKDIV 0 (1 tick = 1 sample = 20 ns).
;
; Config (handin.py): IN_BASE = JMP_PIN = 8 (LINE = ui_in[0]), PULL_THRESH = 12
; (the OSR count counts 2 bits per digit: 6 digits = one 12-bit value),
; no autopush/autopull, TIMEOUT = 577 so that the wait for a symbol's falling
; edge traps exactly when the high run reaches 600 samples, TRAP = `trap`.
; Host presets X = 800 (first output word in packet RAM). MAC: owner 0, EN.
;
; START falls are timed through engine 0's line decoder used as a delay
; line: NRZ, RX_PIN 8, SYNC_FALL, BITINC 64, SAMPLE 32. Every falling edge of
; LINE resets the decoder's phase, so it delivers a bit (RX_CLK, pin 13,
; toggles) a fixed delay D after each fall, and every 1024 clocks while the
; line idles. In IDLE the program waits for an RX_CLK toggle that finds LINE
; low: that is a START fall, D earlier. So the frame check after a frame end
; can run while the next START low has already begun (a GAP of exactly 600 is
; followed), and the START low is still measured to the sample; the START
; low table entries are shifted by D (handin.py).
;
; Packet RAM words 0..799 hold a class table, index = measured value X:
;   low 6 bits  : 48+d symbol low window d (X = L), 52 period window 186..214
;                 (X = P - 1), 55 none
;   bits 15..10 : bit-reversed 6-bit code: 53 START low 372..428 (X = START
;                 low - D - 1), 54 START high 88..112 (X = H - 1), 55 none
; A width is looked up with `mput mac.rd` / `mget y, mac.rdq` and dispatched
; with `mov pc, y` (low field) or `mov pc, ::y` (high field). Words 48..55 of
; pages 0 and 1 are the dispatch stubs; the page decides what a code means
; (page 0: symbol low or START high, page 1: period or START low).
;
; State: CRC V = ~t of the last falling edge (START: of the last edge),
; CRC H = w = 2i+1 (weight of the current digit), MAC A = w, MAC ACC = sum of
; w_i * code_i (code_i = d_i mod 16), ISR = tag + digits of the current
; field, OSR count = 2 x digits in the current field.
; Timing: the wait for a symbol's fall starts 11 clocks after its rise (the
; shortest fill the windows allow is 16) and the wait for the next rise 27
; clocks after the fall (the shortest low is 33). The rise path has no
; branch, so the high-run timeout is exact.
; Output words (MAC WR, from RAM 800 on):
;   0x0010 | C       channel (tag 01, 2 digits)
;   0x2000 | V       one value (tag 10, 6 digits)
;   0xFFFE           frame complete, n and check verified
;   0xFFFF           error (the capture is invalid); the engine stops

.trap trap

; ---------------- page 0 ----------------
    ljmp init                       ; 0, 1
idle:                               ; 2: H = 1 here
    wait any edge 5                 ; RX_CLK toggled: the decoder sampled
    mov x, time                     ; = t(START fall) + D, if it is one
    mov osr, pins
    out null, 11
    out y, 1                        ; RX_BIT (pin 12): the level it sampled
    jmp y--, idle                   ; high: an idle sample, not a START
    mov crc, ~x                     ; V
    set x, 1
    mput mac.mula, x                ; A = w = 1
    mput mac.bias, x                ; ACC = 0 (value bit 0 = 1)
    mov isr, null
    in x, 2                         ; ISR = 01 (channel tag)
    mov osr, null
    out null, 8                     ; OSR count 8: 2 digits fill the channel field
    wait 1 pin 0 timeout            ; START rising edge
    mov x, time
    mov y, crc
    mov crc, ~x                     ; V = ~t(START rise)
    mov x, x + y                    ; X = START low - D - 1
    mput mac.rd, x
    mget y, mac.rdq
    page 1
    mov pc, ::y                     ; START low ok -> sl_ok (page 1)

sym_low:                            ; 25: line low since the fall, V = ~t(fall)
    wait 1 pin 0 timeout
    mov x, crc
    mov x, x + time                 ; X = L (TIME read one tick later)
    mput mac.rd, x
    mget y, mac.rdq
    mov pc, y                       ; symbol window d -> digit_ok (stubs 48..51)
digit_ok:                           ; 31
    in y, 2                         ; digit = code & 3
    mput mac.macc, y                ; ACC += w * code (code = d mod 16)
    out null, 2
sym_high:                           ; 34: line high since the rise
    wait 0 pin 0 timeout            ; trap: high run >= 600, frame end
    mov x, time
    mov y, crc
    mov crc, ~x                     ; V = ~t(this fall)
    mov x, x + y                    ; X = L + H - 1
    mput mac.rd, x
    mget y, mac.rdq
    page 1
    mov pc, y                       ; period ok -> p_ok (page 1)
error0:                             ; 43
    mov x, ~null
    mput mac.wr, x
halt0:
    jmp halt0
    nop                             ; 46, 47 unused
    nop
; stubs 48..55 (page 0: symbol low / START high)
    jmp digit_ok                    ; 48 d=0
    jmp digit_ok                    ; 49 d=1
    jmp digit_ok                    ; 50 d=2
    jmp digit_ok                    ; 51 d=3
    jmp error0                      ; 52 period window
    jmp error0                      ; 53 START low window
    jmp sym_low                     ; 54 START high ok: first symbol
    jmp error0                      ; 55 none
    nop                             ; 56..63 unused
    nop
    nop
    nop
    nop
    nop
    nop
    nop
; ---------------- page 1 ----------------
p_ok:                               ; 64: the period was good
    jmp !osre, w_upd
    mput mac.wr, isr                ; field complete: write it
    mov isr, null
    set x, 2
    in x, 2                         ; ISR = 10 (value tag)
    mov osr, null
w_upd:
    mov crc, crc swap
    mov x, crc
    set y, 2
    mov x, x + y                    ; w += 2
    mov crc, x
    mov crc, crc swap
    mput mac.mula, x                ; A = w
    ljmp sym_low
sl_ok:                              ; 79: START low ok, line high
    wait 0 pin 0 timeout
    mov x, time
    mov y, crc
    mov crc, ~x                     ; V = ~t(first symbol fall)
    mov x, x + y                    ; X = START high - 1
    mput mac.rd, x
    mget y, mac.rdq
    page 0
    mov pc, ::y                     ; START high ok -> sym_low
error1:                             ; 88
    mov x, ~null
    mput mac.wr, x
halt1:
    jmp halt1
    nop                             ; 91..111 unused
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
; stubs 112..119 (page 1: period / START low)
    jmp error1                      ; 48
    jmp error1                      ; 49
    jmp error1                      ; 50
    jmp error1                      ; 51
    jmp p_ok                        ; 52 period ok
    jmp sl_ok                       ; 53 START low ok
    jmp error1                      ; 54
    jmp error1                      ; 55
    nop                             ; 120..127 unused
    nop
    nop
    nop
    nop
    nop
    nop
    nop
; ---------------- page 2 ----------------
trap:                               ; 128: a wait ran into TIMEOUT
    jmp pin, frame_end              ; high >= 600: frame end
    jmp error2                      ; low too long
frame_end:
    out null, 6                     ; exactly 2 digits since the last field?
    jmp !osre, fe1
    jmp error2
fe1:
    out null, 2
    jmp !osre, error2
    mov crc, crc swap               ; V = w = 2n - 1
    mov x, crc
    set y, 19                       ; k >= 1
    skip x>=y
    jmp error2
    set y, 31
    mov y, y + y
    mov y, y + y                    ; 124: k <= 9
    skip x<y
    jmp error2
    mov osr, isr                    ; ISR = 10 a b (the check digits)
    out null, 12
    mov x, ~x                       ; -(w+1)
    mov y, ~null
    mov x, x + y                    ; -(w+2)
    mput mac.mula, x
    out y, 2                        ; a = K div 4
    mput mac.macc, y
    mov x, crc
    mov x, ~x
    mput mac.mula, x
    out y, 2                        ; b = K mod 4
    mput mac.macc, y                ; ACC = sum - (w+2) a - (w+1) b
    mget x, mac.acc0
    mov isr, null
    in x, 4
    mov x, isr                      ; ACC mod 16, 0 if the check holds
    jmp !x, good
    jmp error2
good:
    set x, 1
    mov x, ~x
    mput mac.wr, x                  ; 0xFFFE: frame complete
    set x, 1
set_h1:
    mov crc, x
    mov crc, crc swap               ; H = w = 1 for the next frame
    ljmp idle
init:                               ; first start: X = 800 from the host
    mput mac.pw, x                  ; output pointer
    set x, 1
    jmp set_h1
error2:
    mov x, ~null
    mput mac.wr, x                  ; 0xFFFF: error
halt2:
    jmp halt2
