; SD card bus (SD mode) host: command line + clock, engine 0.
; Pins: CMD = pin 0 (OUT_BASE = SET_BASE = 0, counts 1), CLK = pin 8 (side-set).
; CLKDIV = 67: one tick = 68 chip clocks. EVERY instruction takes exactly one
; tick and the side-set value alternates 0,1,0,1 on every path, so CLK is a
; square wave with period 136 clocks (367.6 kHz <= 400 kHz). CMD is written
; only by side-0 instructions, i.e. in the clock where CLK falls; the card
; samples it 68 clocks later on the rising edge.
; Host pushes 3 words per command: cmd index (0..63), arg[31:16], arg[15:0].
; Config: autopull, pull_thresh 16, OUT shifts left (MSB first),
; CRC_OUT on, CRCPOLY 0x1200 (CRC-7 left-justified).
.side_set 1

    set pindirs, 0     side 0      ; CMD released (pulled up)
    set y, 14          side 1
pw_outer:                          ; power-up: 15 x 33 = 495 CLK cycles, CMD high
    set x, 31          side 0      ; (67k clocks = 1.35 ms) before any command
pw_inner:
    nop                side 1
    jmp x--, pw_inner  side 0
    jmp y--, pw_outer  side 1
.wrap_target
idle:                              ; CLK keeps running while idle
    skip txdata        side 0
    jmp idle           side 1      ; cancelled when a command is queued
    clr flag, 0        side 0      ; busy
    set x, 9           side 1
    set pins, 0        side 0      ; CMD data 0, still released (wire high)
    mov isr, x         side 1
    out null, 10       side 0      ; autopull the cmd word, drop its 10 zero MSBs
    in null, 9         side 1      ; ISR = 9 << 9 = 0x1200
    set y, 30          side 0
    mov crc, isr       side 1      ; CRC state after start bit 0, transmission bit 1
    set pindirs, 1     side 0      ; START bit: drive CMD low
    set x, 5           side 1
    set pins, 1        side 0      ; TRANSMISSION bit 1
    nop                side 1
idx:
    out pins, 1        side 0      ; command index [45:40] (fed to CRC)
    jmp x--, idx       side 1
arg:
    out pins, 1        side 0      ; argument [39:9], autopulls arg_hi, arg_lo
    jmp y--, arg       side 1
    out pins, 1        side 0      ; argument bit [8]
    mov osr, crc       side 1      ; CRC7 in OSR[15:9]
    out pins, 1        side 0      ; CRC bit 6
    set x, 5           side 1
crc:
    out pins, 1        side 0      ; CRC bits 5..0
    jmp x--, crc       side 1
    set pins, 1        side 0      ; END bit 1
    set y, 7           side 1
    set pindirs, 0     side 0      ; release CMD for the card's response
    out null, 9        side 1      ; OSR count 7 + 9 = 16: empty for next autopull
resp_outer:                        ; 8 x 31 = 248 CLK cycles: covers N_CR <= 64,
    set x, 29          side 0      ; a 136-bit R2 and N_RC >= 8, with margin
resp_inner:
    nop                side 1
    jmp x--, resp_inner side 0
    jmp y--, resp_outer side 1
    set flag, 0        side 0      ; done: command, response and trailing cycles
    nop                side 1
.wrap
