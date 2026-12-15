.program sd_host
; SD-mode host (controller) on the CMD line: sends 48-bit command tokens
; with the CRC7 computed on chip, then releases CMD, clocks the card's
; response in and hands it to the host.
;
; Pins: CMD = OUT_BASE = SET_BASE = IN_BASE = JMP_PIN (a uio pin, pulled up
; when released); CLK = SIDE_BASE (side-set, idles low).
; Config: SET_COUNT 1, OUT_COUNT 1, shift left (MSB first), no autopull,
; autopush at 16, CRC_OUT with CRCPOLY 0x1200 (CRC7, x^7 + x^3 + 1).
;
; Per command the host pushes three words:
;   w0 = 0x4000 | index << 8 | arg[31:24]   (start bit 0, transmission bit 1)
;   w1 = arg[23:8]
;   w2 = arg[7:0] << 8 | R,  R = response bits after the start bit
;        (47 or 135), 0 = no response expected.
; With a response, the engine pushes it MSB first in 16-bit words
; (48 bits: 3 words + one empty push; 136 bits: 8 words + 8 bits in the
; low byte of a 9th). If no start bit comes within 63 clocks it gives up
; (and pushes nothing).
;
; One SD clock = (1 + D) ticks low + (1 + D) ticks high (longer where noted).
; Data changes only while CLK is low; the card's bits are sampled on the
; rising edge, which comes 2(1 + D) ticks after the card's falling edge.
.side_set 1
.define D 2
.wrap_target
cmd:
    pull block          side 0      ; w0 (CLK held low until the host sends)
    mov crc, null       side 0      ; CRC7 starts at 0
    set pindirs, 1      side 0      ; drive CMD (PIN_OUT is already 1: no glitch)
    set y, 1            side 0      ; two full 16-bit words
word:
    set x, 15           side 0
b16:
    out pins, 1         side 0 [D]  ; CLK low: next bit on CMD (fed to CRC)
    jmp x--, b16        side 1 [D]  ; CLK high: the card samples
    pull block          side 0      ; w1, then w2
    jmp y--, word       side 0
    set x, 7            side 0
b8:
    out pins, 1         side 0 [D]  ; arg[7:0]
    jmp x--, b8         side 1 [D]
    out y, 8            side 0      ; response length (8-bit OUT: not fed to CRC)
    mov osr, crc        side 0      ; CRC7 in OSR[15:9]
    set x, 6            side 0
bcrc:
    out pins, 1         side 0 [D]
    jmp x--, bcrc       side 1 [D]
    set pins, 1         side 0 [D]  ; end bit
    nop                 side 1 [D]
    set pindirs, 0      side 0      ; release CMD to the card
    jmp !y, tail0       side 0      ; no response (CMD0)
    set x, 31           side 0
    mov x, x + x        side 0      ; 62: look for the start bit for up to 63 clocks
hunt:
    jmp x--, h1         side 0 [D]
    jmp tail0           side 0      ; no response: give up
h1:
    jmp pin, hunt       side 1 [D]  ; rising edge: CMD still high, keep clocking
    in null, 1          side 1      ; start bit (0)
    mov x, y            side 1
    jmp x--, rbit       side 1      ; X = R - 1: R more bits
rbit:
    nop                 side 0 [D]
    in pins, 1          side 1 [D]  ; rising edge: sample CMD (autopush at 16)
    jmp x--, rbit       side 1
    push block          side 1      ; the partial (or empty) last word
tail0:
    set x, 7            side 0      ; 8 idle clocks (N_CC) before the next command
tail:
    nop                 side 0 [D]
    jmp x--, tail       side 1 [D]
.wrap
