.program swim_host
; STM8 SWIM host (low speed), one open-drain wire.
;
; One tick = 6 clocks (CLKDIV = 5): 1/8.33 MHz, the SWIM clock of an HSI
; of 8.33 MHz. A bit is 22 ticks, falling edge to falling edge:
;   0: 19 ticks low, 3 high      1: 3 ticks low, 19 high
; PIN_OUT stays 0; the program drives the direction (1 = pull low).
; Config: out_base = set_base = in_base = SWIM pin, out_count = set_count = 1,
;         crc_out, crc_poly = 0x8000 (CRC-1: CRC[15] is the running parity),
;         ISR empty (restart).
;
; 1. Entry sequence: a lead-in low, then 4 periods at ~1 kHz and 4 at ~2 kHz,
;    each period high then low and ending with a rising edge. All rising
;    edges are spaced exactly P1 = 8332 ticks, then P2 = 4166 ticks.
; 2. Wait for the target's synchronisation frame (a long low).
; 3. Frames. Each TX word is one frame:
;      [15:12] n - 1 (2 for a 3-bit command, 7 for a byte)
;      [11:..] the n data bits, MSB first
;    Sent as: start bit 0, n data bits, parity (XOR of the data bits, from
;    the CRC unit), then the line is released and the program waits for the
;    target's ACK pulse before taking the next word.

    ; K = 519 in ISR: delay loops of 8 x 520 or 4 x 520 ticks
    set x, 16
    in x, 5
    set x, 7
    in x, 5                 ; ISR = 0b10000_00111 = 519
    mov y, isr      [31]    ; lead-in: line still high
    set pindirs, 1          ; lead-in low (8 x 520 ticks)
lead:
    jmp y--, lead   [7]
    set pindirs, 0          ; R0: rising edge
    set x, 3                ; (same 1 tick as the jmp x-- below)
khz1:                       ; period = 1 + 1 + 1 + 7 + 4160 + 1 + 1 + 4160 = 8332
    mov y, isr      [7]     ; high half
h1:
    jmp y--, h1     [7]
    set pindirs, 1          ; low half
    mov y, isr
l1:
    jmp y--, l1     [7]
    set pindirs, 0          ; rising edge
    jmp x--, khz1
    set x, 3                ; boundary period: 1+1+1 + 2080+1+1+1+2080 = 4166
khz2:                       ; period = 1 + 2080 + 1 + 1 + 2080 + 2 + 1 = 4166
    mov y, isr
h2:
    jmp y--, h2     [3]
    set pindirs, 1
    mov y, isr
l2:
    jmp y--, l2     [3]
    set pindirs, 0  [1]     ; rising edge (2 ticks: keeps every period 4166)
    jmp x--, khz2

    wait 0 pin 0            ; the target's synchronisation frame
    wait 1 pin 0

.wrap_target
frame:
    pull
    out y, 4                ; n - 1
    mov crc, null           ; parity = 0
    set pindirs, 1  [19]    ; start bit 0: 20 low
    set pindirs, 0  [1]     ;              2 high
bit:
    set pindirs, 1  [1]     ; 2 low
    out x, 1                ; 1 low (the bit also goes into the parity)
    mov pindirs, ~x [15]    ; 16: low for a 0, high for a 1
    set pindirs, 0  [1]     ; 2 high
    jmp y--, bit            ; 1  -> 22 ticks
    set pindirs, 1          ; parity bit, same shape
    mov osr, crc            ; OSR[15] = parity
    out x, 1
    mov pindirs, ~x [15]
    set pindirs, 0  [1]     ; release
    wait 0 pin 0            ; the target's ACK
    wait 1 pin 0    [3]
.wrap
