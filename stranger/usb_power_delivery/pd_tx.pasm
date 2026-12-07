; USB Power Delivery BMC transmitter (one engine, two pages).
;
; The firmware does all the line coding: 64-bit preamble, SOP (Sync-1 x3,
; Sync-2), 4b5b encoding of every data nibble (jump table), the CRC-32 of
; header + data objects (the chip's CRC unit in 32-bit mode, Ethernet
; polynomial), the CRC's 4b5b symbols, EOP, and biphase-mark coding.
;
; Host setup (attempt.py): CLKDIV 3 (4 clocks a tick), CC on pin 8 with
; OUT_BASE = SET_BASE = IN_BASE = 8, OUT_COUNT = SET_COUNT = 1, OUT_RIGHT,
; PULL_THRESH 16, CRC_OUT + CRC32 + CRC_FCS, CRCPOLY 0x04C1 / 0x1DB7,
; and CTRL.LOOPBACK so that `mov pins, ~pins` reads back the CC level.
; A packet's 16-bit words (header, then each data object low half first)
; come through DMA channel 0; the packet ends when the TX FIFO runs dry.
; At the end the engine raises flag 0.
;
; Timing: half a bit (one UI) = 21 ticks = 84 clocks, a bit = 168 clocks
; (297.6 kbit/s at 50 MHz; USB PD allows 270-330 kbit/s).
;
; Registers: X = 5b code / bit test, Y = return address (page 1, 0-31),
; ISR = symbol shift register (current bit at ISR[15]) and table index,
; OSR = data word, CRC = CRC-32.

.define R_SOP2   0
.define R_SOP3   4
.define R_SOP4   8
.define R_EOP    12
.define R_CRC2   20
.define R_CRC1   25
.define R_DATA   29

; ---------------- page 0: words 0-31 entry + emitter, 32-63 4b5b table
start:
    pull                        ; idle until a packet's first word arrives
    ljmp init                   ; (2 words)

; emit: send the 5-bit code in X (first bit = X bit 0) as 5 BMC bits, then
; return to page 1 at Y. Each bit: a toggle at its start, and a toggle at
; its middle for a 1. The caller's path from `mov pc, y` to the next
; emit (or final edge) is 18 ticks.
emit:
    mov pins, ~pins     [17]    ; bit 0 start             t = 0
    mov isr, ::x                ;                          18
    mov x, isr                  ;                          19
    skip !xneg                  ;                          20
    mov pins, ~pins     [9]     ; middle if 1              21
    in null, 1          [10]    ;                          31 -> 42

    mov pins, ~pins     [18]    ; bit 1
    mov x, isr
    skip !xneg
    mov pins, ~pins     [9]
    in null, 1          [10]

    mov pins, ~pins     [18]    ; bit 2
    mov x, isr
    skip !xneg
    mov pins, ~pins     [9]
    in null, 1          [10]

    mov pins, ~pins     [18]    ; bit 3
    mov x, isr
    skip !xneg
    mov pins, ~pins     [9]
    in null, 1          [10]

    mov pins, ~pins     [18]    ; bit 4
    mov x, isr
    skip !xneg
    mov pins, ~pins             ; 21
    page 1                      ; 22
    mov pc, y                   ; 23 -> caller has 18 ticks until t = 42

    nop                         ; padding to word 32
    nop

; 4b5b table: entry for nibble n at 32 + 2n (ISR = ...1 nnnn 0)
    set x, 30                   ; 0
    jmp emit
    set x, 9                    ; 1
    jmp emit
    set x, 20                   ; 2
    jmp emit
    set x, 21                   ; 3
    jmp emit
    set x, 10                   ; 4
    jmp emit
    set x, 11                   ; 5
    jmp emit
    set x, 14                   ; 6
    jmp emit
    set x, 15                   ; 7
    jmp emit
    set x, 18                   ; 8
    jmp emit
    set x, 19                   ; 9
    jmp emit
    set x, 22                   ; A
    jmp emit
    set x, 23                   ; B
    jmp emit
    set x, 26                   ; C
    jmp emit
    set x, 27                   ; D
    jmp emit
    set x, 28                   ; E
    jmp emit
    set x, 29                   ; F
    jmp emit

; ---------------- page 1: control. Return points at 0-31.
r_sop2:                         ; = R_SOP2: second Sync-1
    set x, 24           [14]
    set y, R_SOP3
    ljmp emit                   ; (page 0 + jmp: 2 ticks)
r_sop3:                         ; third Sync-1
    set x, 24           [14]
    set y, R_SOP4
    ljmp emit                   ; (page 0 + jmp: 2 ticks)
r_sop4:                         ; Sync-2, then the data
    set x, 17           [14]
    set y, R_DATA
    ljmp emit                   ; (page 0 + jmp: 2 ticks)
r_eop:                          ; after EOP: the final edge, then idle
    nop                 [17]
    mov pins, ~pins     [31]    ; end of the last bit
    nop                 [31]
    nop                 [31]
    set pins, 0                 ; idle low (more than 3 UI later: no bit)
    set flag, 0                 ; tell the host the packet is out
    ljmp start
r_crc2:                         ; second CRC half
    jmp !osre, cpad
    set x, 13           [13]    ; EOP
    set y, R_EOP
    ljmp emit                   ; (page 0 + jmp: 2 ticks)
r_crc1:                         ; first CRC half
    jmp !osre, cpad
    mov osr, crc                ; second 16 bits of the FCS (V = old H)
    set y, R_CRC2
    jmp cnib            [2]
r_data:                         ; data nibbles
    jmp !osre, dpad
    skip txdata
    jmp crc_start               ; FIFO dry: the data is done
    pull
dnib:
    mov isr, ~null
    in osr, 4                   ; next nibble
    in null, 1                  ; ISR low 6 bits = 1 nnnn 0
    out null, 1                 ; four bits into the CRC
    out null, 1
    out null, 1
    out null, 1
    page 0
    mov pc, isr         [3]
dpad:
    jmp dnib            [2]
crc_start:
    mov osr, crc                ; first 16 bits of the FCS, in sending order
    mov crc, crc swap
    set y, R_CRC1
cnib:
    mov isr, ~null
    in osr, 4
    in null, 1
    out null, 4                 ; (n = 4: not fed to the CRC)
    page 0
    mov pc, isr         [4]
cpad:
    jmp cnib            [4]

    ; padding to page 2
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

; ---------------- page 2: packet start, preamble
init:
    mov crc, ~null              ; CRC-32 preset 0xFFFFFFFF
    mov crc, crc swap
    mov crc, ~null
    set x, 31
    set y, R_SOP2
pre:                            ; 32 x (0, 1): 64 preamble bits
    mov pins, ~pins     [31]    ; 0: start                 t = 0
    nop                 [9]
    mov pins, ~pins     [20]    ; 1: start                 42
    mov pins, ~pins     [15]    ;    middle                63
    jmp x--, prepad     [1]     ;                          79
    set x, 24                   ; first Sync-1             81
    ljmp emit                   ; (page 0 + jmp: 2 ticks)                    ;                          83 -> 84
prepad:
    jmp pre             [2]     ;                          81 -> 84
