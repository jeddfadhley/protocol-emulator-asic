; usb_ls_tx: USB low-speed packet transmitter for PEMU: SYNC, NRZI,
; bit stuffing, CRC16 on chip, EOP.
; Clock 50 MHz, CLKDIV 0: one bit = 33 ticks (1.515 Mbit/s, +1.0%; USB LS allows 1.5%).
; Pins: OUT_BASE = SET_BASE = 8 (D+) and 9 (D-), OUT_COUNT = SET_COUNT = 2.
; Low-speed J = D- high = 0b10, K = 0b01, SE0 = 0b00.
; ISR holds the line state (low 2 bits); `mov isr, ~isr` toggles J/K.
; X = ones still allowed before a stuff bit, Y = bits left in the phase.
; Flags 0/1 = phase (PID done, data done).
; SHIFT: OUT_RIGHT, AUTOPULL (threshold 16), CRC_OUT; CRCPOLY = 0x8005.
; Host stream per packet (TX FIFO, fed by DMA): PID (low 8 bits),
; 8 * nbytes, then the data bytes packed little-endian in 16-bit words.
; Page 0 only holds the entry (and padding); the bit loop lives in page 1
; so that `out pc, 1` lands on page-1 words 0 (bit 0) and 1 (bit 1).
    ljmp init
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
    nop
    nop
; ---------------- page 1 (address 64) ----------------
; Bit slot S: S+0 `out pc, 1`; a 0 bit (or stuff bit) changes the pins at
; S+3; the next slot starts at S+33. Every path below is counted in ticks.
    jmp zero                  ; 64: data bit 0                   S+1
    jmp x--, tail [3]         ; 65: data bit 1 (X != 0)          S+1..S+4
                              ;     (the delay runs whether or not it jumps)
    jmp zero [29]             ; 66: the sixth 1: stuff bit next  S+5..S+34 -> zero at (S+33)+2
zero:
    mov isr, ~isr             ; toggle J/K                       S+2
    mov pins, isr             ; the transition                   S+3
    set x, 5                  ;                                  S+4
tail:
    jmp !y, phase_end         ;                                  S+5
    jmp y--, bitloop [26]     ; Y != 0 here: always jumps        S+6..S+32
bitloop:
    out pc, 1                 ; autopull; CRC_OUT feeds the bit  S+0

phase_end:                    ; the phase's last bit was sent    S+6
    skip !flag 0
    jmp after_pid             ;                                  S+7
    set flag, 0               ; PID sent: start the data field   S+8
    pull block                ; the count word                   S+9
    out y, 16                 ; Y = 8 * nbytes                   S+10
    mov crc, ~null            ; CRC16 preset 0xFFFF              S+11
    jmp !y, crcblk            ; no data: straight to the CRC     S+12
    jmp y--, bitloop [19]     ; Y = 8n - 1                       S+13..S+32
after_pid:
    skip !flag 1              ;                                  S+8
    jmp eop [3]               ;                                  S+9..S+12
crcblk:
    set flag, 1               ;                                  S+13
    mov y, ~crc               ; the CRC is sent inverted,
    mov osr, ::y              ; MSB first (OUT_RIGHT: bit-reverse)
    set y, 15                 ; 16 bits                          S+16
    jmp bitloop [15]          ;                                  S+17..S+32
eop:
    set y, 2                  ;                                  S+13
    mov isr, y [21]           ; line state back to J             S+14..S+35
    set pins, 0 [31]          ; SE0 for two bit times            S+36..S+67
    nop [31]                  ;                                  S+68..S+99
    nop [1]                   ;                                  S+100..S+101
    set pins, 2               ; J                                S+102
    clr flag, 0
    clr flag, 1 [31]
    jmp packet [31]           ; idle J before the next packet

init:
    set y, 2
    mov isr, y                ; line state J
    set pins, 2               ; drive idle J
packet:
    pull block                ; PID word (blocks while idle)
    set y, 6
sync:                         ; SYNC: seven toggles (KJKJKJK) ...
    mov isr, ~isr
    mov pins, isr [30]        ; W
    jmp y--, sync             ; W+31
    set x, 4                  ; ... then K held (one 1 counted)   W+32
    set y, 7 [28]             ; PID: 8 bits                       W+33..W+61
    jmp bitloop               ; W+62 -> PID slot at W+63, its edge at W+66
