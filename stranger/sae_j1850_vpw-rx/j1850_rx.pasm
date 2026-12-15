.program j1850_vpw_rx
; SAE J1850 VPW 1X bus monitor (receive only).
; Engine config (handin.py): CLKDIV 49 -> 1 tick = 1 us at 50 MHz.
; IN_BASE = 8 and JMP_PIN = 8: "pin 0" is ui_in[0], the bus (1 = active).
; SHIFT: MSB-first, AUTOPUSH at 8 bits, CRC_IN; CRCPOLY = 0x1D00 (CRC-8 J1850).
; TIMEOUT = 185: a passive wait that lasts ~200 us is end of frame (trap).
;
; Every symbol is timed with TIME: at each edge, X = ~start (kept in OSR),
; OSR = ~now, X = X + now = width in ticks (us). The same 3 instructions
; follow every edge wait, so the read offsets cancel.
; Bit = long XOR active: passive short 0 / long 1, active short 1 / long 0.
; Short/long threshold 96 us; long/SOF threshold 160 us.
; RX words: each byte (header, data, CRC) as 0x00XX, then one marker:
; 0xFFFF = frame ended, CRC residue correct; 0x3BFF = CRC wrong.
.trap eof

idle:
    wait 0 pin 0                ; bus passive
    wait 1 pin 0                ; rising edge: SOF candidate
    nop                         ; same slot as "mov x, osr" below
    mov osr, ~time
    wait 0 pin 0
    mov x, osr
    mov osr, ~time
    mov x, x + time             ; X = active width (us)
    set y, 20
    mov y, y + y
    mov y, y + y
    mov y, y + y                ; Y = 160
    skip x>=y                   ; SOF: cancel the jump
    jmp idle                    ; too short for SOF: ignore it
frame:
    mov isr, null               ; empty ISR, bit count 0
    set y, 31
    mov y, y + y
    mov y, y + y
    mov y, y + y                ; 248
    set x, 7
    mov y, y + x                ; 255
    mov crc, ~y                 ; CRC preset 0xFF00 (0xFF, left-justified)
passive:
    wait 1 pin 0 timeout        ; end of passive symbol, or EOF -> trap
    mov x, osr
    mov osr, ~time
    mov x, x + time             ; X = passive width
    set y, 24
    mov y, y + y
    mov y, y + y                ; Y = 96
    skip x<y                    ; short: keep Y = 96 (bit 0)
    set y, 1                    ; long: bit 1
    in y, 1                     ; bit -> ISR and CRC (autopush at 8)
active:
    wait 0 pin 0
    mov x, osr
    mov osr, ~time
    mov x, x + time             ; X = active width
    set y, 20
    mov y, y + y
    mov y, y + y
    mov y, y + y                ; Y = 160
    skip x<y                    ; normal symbol: cancel the jump
    jmp frame                   ; SOF-length pulse inside a frame: restart
    set y, 24
    mov y, y + y
    mov y, y + y                ; Y = 96
    skip x>=y                   ; long: keep Y = 96 (bit 0)
    set y, 1                    ; short: bit 1
    in y, 1
    jmp passive
eof:                            ; bus passive > ~200 us after the last edge
    set x, 4
    set y, 31
    mov y, y + x                ; 35 = 0b100011
    mov y, ::y                  ; 0xC400: CRC-8 J1850 residue, left-justified
    mov x, crc
    mov isr, ~null              ; marker 0xFFFF: good frame
    skip x==y
    mov isr, ~y                 ; marker 0x3BFF: bad CRC
    push block
    jmp idle
