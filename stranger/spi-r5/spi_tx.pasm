; SPI controller (master), mode 0 (CPOL 0, CPHA 0), 8-bit words, MSB first.
; Engine config (handin.py): CLKDIV 1 (1 tick = 2 clocks = 40 ns at 50 MHz),
; side-set 1 bit = SCK (pin 8), OUT 1 bit = MOSI (pin 9), SET 1 bit = CS# (pin 10),
; shift left (MSB first), autopull at 16 bits.
; Host words per message: [N-1], then the N bytes packed two per word, big-endian
; (first byte in bits 15..8); for odd N the last word's low byte is not sent.
.side_set 1
.wrap_target
    out x, 16           side 0          ; X = N-1 (autopull; stalls here between messages)
    set pins, 0         side 0 [12]     ; CS# low; lead 13 ticks + 1 before MOSI
byte:
    set y, 7            side 0          ; 8 bits per byte
bit:
    out pins, 1         side 0 [12]     ; SCK falls (or stays low), MOSI = next bit: low 13 ticks
    jmp y--, bit        side 1 [12]     ; SCK high 13 ticks; peripheral samples on the rise
    jmp x--, byte       side 0          ; SCK falls after the 8th bit; next byte
    skip osre           side 0 [6]      ; odd N: drop the unused low byte of the last word
    out null, 8         side 0 [6]      ;   (cancelled when the OSR is already empty)
    set pins, 1         side 0 [12]     ; CS# high (trail 15 ticks), then idle >= 14 ticks
.wrap
