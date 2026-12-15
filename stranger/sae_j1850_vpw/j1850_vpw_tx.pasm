.program j1850_vpw_tx
; SAE J1850 VPW transmitter, 1x speed (10.4 kbit/s), with the J1850 CRC-8
; checksum generated on chip by the CRC unit.
;
; One tick = 1 us: CLKDIV = 49 at 50 MHz.
; Bus: idle / passive = low, active = high (pin set_base, set_count = 1).
; SOF = active 200 us. Data bits alternate passive, active, passive, ...
;   passive: 0 = short (64 us), 1 = long (128 us)
;   active:  1 = short (64 us), 0 = long (128 us)
; EOF/IFS = passive >= 240 us; we idle 512 us after every frame.
;
; Config: set_base = TX pin, set_count = 1, MSB first (shift left),
;   no autopull, pull_thresh = 8, crc_out, CRCPOLY = 0x1D00.
; Words from the host: (number of bytes - 1), then each byte as byte << 8.
; The checksum byte is not sent by the host: the firmware appends ~CRC8
; (poly 0x1D, preset 0xFF, final xor 0xFF).
;
; Every symbol is 64 or 128 ticks from one edge to the next, except the
; last symbol of a byte: +2 ticks after a data byte (66/130), +7 before the
; checksum byte (71/135). All are well inside J1850's receive windows.

.wrap_target
frame:
    pull block              ; byte count - 1
    out y, 16               ; Y counts the remaining data bytes
    mov isr, ~null          ; ISR = 0xFFFF
    in null, 8              ; ISR = 0xFF00: CRC-8 preset 0xFF, left-justified;
    mov crc, isr            ; ISR stays non-zero: "checksum still to send"
    pull block              ; first byte, fetched before the SOF starts
    set pins, 1     [2]     ; SOF: active for 3 + 4 + 192 + 1 = 200 ticks
    set x, 23       [3]
sof:
    jmp x--, sof    [7]     ; 24 x 8 = 192
    jmp pair
nextbyte:
    pull block              ; next data byte
pair:
    set pins, 0             ; t = 0: passive symbol
    out x, 1                ; t = 1: data bit (feeds the CRC)
    jmp !x, ps              ; t = 2: passive 0 is short
    set x, 14       [3]     ; long: 4 + 60 extra ticks
pl:
    jmp x--, pl     [3]
ps:
    set x, 13       [2]     ; t = 3: 3 + 56 + 2 = 61 more ticks
pd:
    jmp x--, pd     [3]
    nop             [1]
    set pins, 1             ; t = 64 (or 128): active symbol
    out x, 1
    jmp x--, as             ; active 1 is short
    set x, 14       [3]     ; active 0: long
al:
    jmp x--, al     [3]
as:
    set x, 13       [2]
ad:
    jmp x--, ad     [3]
    jmp !osre, pair [1]     ; bits left in this byte
    jmp y--, nextbyte       ; data bytes left
    mov x, isr              ; ISR != 0: the checksum is still to send
    jmp !x, eof
    mov isr, null
    mov osr, ~crc           ; top 8 bits = ~CRC8 (low byte of CRC is 0)
    set y, 0                ; so that the checksum is the last byte
    jmp pair
eof:
    set pins, 0             ; end of the last active symbol
    set x, 31       [15]
idle:
    jmp x--, idle   [15]    ; 16 + 512 ticks of passive: EOF and IFS
.wrap
