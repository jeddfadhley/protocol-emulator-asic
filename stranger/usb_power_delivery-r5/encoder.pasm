; USB PD BMC transmitter, engine 0: the encoder.
; Hands the line engine (engine 1, bmc.pasm) one bit at a time:
;   flag 0 = "send a 0", flag 1 = "send a 1", flag 2 then flag 0 = "end of frame";
;   engine 1 answers each with flag 3 (taken).
; Config: OUT_RIGHT, IN_RIGHT, PULL_THRESH 16, CRC_OUT, CRC32, CRC_FCS,
;   CRCPOLY 0x04C1 / CRCPOLY_X 0x1DB7. No pins.
; Host pushes: header, then each data object as low 16 bits, high 16 bits.
; Registers: X = 16-bit data words left, Y = return address (page 0) of a
;   4b5b symbol routine, ISR = nibble, OSR = data, CRC = CRC-32.
.program pd_encoder
.define RD 14
.define R1 24
.define R2 31
; ---------------- page 0: frame control, all return points ----------------
    jmp start                  ; restart lands here
dnib:                          ; one nibble of header/data, fed to the CRC bit by bit
    mov isr, null
    out y, 1
    in y, 1
    out y, 1
    in y, 1
    out y, 1
    in y, 1
    out y, 1
    in y, 1
    in null, 12                ; ISR = nibble
    set y, RD
    page 1
    mov pc, isr                ; -> symbol table
rd:
    jmp !osre, dnib
    jmp !x, crc
    jmp x--, pw
pw:
    pull block                 ; next 16 bits of a data object
    jmp dnib
crc:
    mov osr, crc               ; CRC bits 15..0 (FCS view: bitrev16(~V))
c1:
    out isr, 4                 ; (n > 1: CRC not fed while it is sent)
    set y, R1
    page 1
    mov pc, isr
r1:
    jmp !osre, c1
    mov crc, crc swap
    mov osr, crc               ; CRC bits 31..16
c2:
    out isr, 4
    set y, R2
    page 1
    mov pc, isr
r2:
    jmp !osre, c2
    ljmp eop
start:
    pull block                 ; header (waits here between frames)
    mov y, osr
    out null, 12               ; (n > 1: does not feed the CRC)
    out x, 3                   ; X = Number of Data Objects (bits 14..12)
    mov osr, y                 ; header back in OSR, 16 bits to send
    mov x, x + x               ; X = 16-bit words of data objects
    mov crc, ~null             ; CRC preset 0xFFFFFFFF
    mov crc, crc swap
    mov crc, ~null
    ljmp preamble              ; preamble + SOP, comes back to dnib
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
; ---------------- page 1: symbol table (index = nibble) ----------------
    jmp t0
    jmp t1
    jmp t2
    jmp t3
    jmp t4
    jmp t5
    jmp t6
    jmp t7
    jmp t8
    jmp t9
    jmp ta
    jmp tb
    jmp tc
    jmp td
    jmp te
    jmp tf
t0:
    ljmp sym0
t1:
    ljmp sym1
t2:
    ljmp sym2
t3:
    ljmp sym3
t4:
    ljmp sym4
t5:
    ljmp sym5
t6:
    ljmp sym6
t7:
    ljmp sym7
t8:
    ljmp sym8
t9:
    ljmp sym9
ta:
    ljmp syma
tb:
    ljmp symb
tc:
    ljmp symc
td:
    ljmp symd
te:
    ljmp syme
tf:
    ljmp symf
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
; ---------------- page 2: preamble and SOP ----------------
preamble:
    set y, 31                  ; 32 x (0, 1) = 64 bits
pre:
    set flag, 0            ; bit 0
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 1            ; bit 1
    wait 1 flag 3            ; until the line engine has taken it
    jmp y--, pre
    ; SOP: Sync-1 x3, Sync-2
    set flag, 0            ; bit 0
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 0            ; bit 0
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 0            ; bit 0
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 1            ; bit 1
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 1            ; bit 1
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 0            ; bit 0
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 0            ; bit 0
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 0            ; bit 0
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 1            ; bit 1
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 1            ; bit 1
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 0            ; bit 0
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 0            ; bit 0
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 0            ; bit 0
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 1            ; bit 1
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 1            ; bit 1
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 1            ; bit 1
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 0            ; bit 0
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 0            ; bit 0
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 0            ; bit 0
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 1            ; bit 1
    wait 1 flag 3            ; until the line engine has taken it
    ljmp dnib
eop:
    set flag, 1            ; bit 1
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 0            ; bit 0
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 1            ; bit 1
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 1            ; bit 1
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 0            ; bit 0
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 2                ; end of frame: trailing edge, then idle
    set flag, 0
    wait 1 flag 3              ; taken after the inter-frame gap
    ljmp start
; ---------------- symbol routines: 5 bits, return to Y in page 0 ----------------
sym0:                       ; 0 = 11110
    set flag, 0            ; bit 0
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 1            ; bit 1
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 1            ; bit 1
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 1            ; bit 1
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 1            ; bit 1
    wait 1 flag 3            ; until the line engine has taken it
    page 0
    mov pc, y
sym1:                       ; 1 = 01001
    set flag, 1            ; bit 1
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 0            ; bit 0
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 0            ; bit 0
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 1            ; bit 1
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 0            ; bit 0
    wait 1 flag 3            ; until the line engine has taken it
    page 0
    mov pc, y
sym2:                       ; 2 = 10100
    set flag, 0            ; bit 0
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 0            ; bit 0
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 1            ; bit 1
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 0            ; bit 0
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 1            ; bit 1
    wait 1 flag 3            ; until the line engine has taken it
    page 0
    mov pc, y
sym3:                       ; 3 = 10101
    set flag, 1            ; bit 1
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 0            ; bit 0
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 1            ; bit 1
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 0            ; bit 0
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 1            ; bit 1
    wait 1 flag 3            ; until the line engine has taken it
    page 0
    mov pc, y
sym4:                       ; 4 = 01010
    set flag, 0            ; bit 0
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 1            ; bit 1
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 0            ; bit 0
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 1            ; bit 1
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 0            ; bit 0
    wait 1 flag 3            ; until the line engine has taken it
    page 0
    mov pc, y
sym5:                       ; 5 = 01011
    set flag, 1            ; bit 1
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 1            ; bit 1
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 0            ; bit 0
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 1            ; bit 1
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 0            ; bit 0
    wait 1 flag 3            ; until the line engine has taken it
    page 0
    mov pc, y
sym6:                       ; 6 = 01110
    set flag, 0            ; bit 0
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 1            ; bit 1
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 1            ; bit 1
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 1            ; bit 1
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 0            ; bit 0
    wait 1 flag 3            ; until the line engine has taken it
    page 0
    mov pc, y
sym7:                       ; 7 = 01111
    set flag, 1            ; bit 1
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 1            ; bit 1
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 1            ; bit 1
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 1            ; bit 1
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 0            ; bit 0
    wait 1 flag 3            ; until the line engine has taken it
    page 0
    mov pc, y
sym8:                       ; 8 = 10010
    set flag, 0            ; bit 0
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 1            ; bit 1
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 0            ; bit 0
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 0            ; bit 0
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 1            ; bit 1
    wait 1 flag 3            ; until the line engine has taken it
    page 0
    mov pc, y
sym9:                       ; 9 = 10011
    set flag, 1            ; bit 1
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 1            ; bit 1
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 0            ; bit 0
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 0            ; bit 0
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 1            ; bit 1
    wait 1 flag 3            ; until the line engine has taken it
    page 0
    mov pc, y
syma:                       ; A = 10110
    set flag, 0            ; bit 0
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 1            ; bit 1
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 1            ; bit 1
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 0            ; bit 0
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 1            ; bit 1
    wait 1 flag 3            ; until the line engine has taken it
    page 0
    mov pc, y
symb:                       ; B = 10111
    set flag, 1            ; bit 1
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 1            ; bit 1
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 1            ; bit 1
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 0            ; bit 0
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 1            ; bit 1
    wait 1 flag 3            ; until the line engine has taken it
    page 0
    mov pc, y
symc:                       ; C = 11010
    set flag, 0            ; bit 0
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 1            ; bit 1
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 0            ; bit 0
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 1            ; bit 1
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 1            ; bit 1
    wait 1 flag 3            ; until the line engine has taken it
    page 0
    mov pc, y
symd:                       ; D = 11011
    set flag, 1            ; bit 1
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 1            ; bit 1
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 0            ; bit 0
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 1            ; bit 1
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 1            ; bit 1
    wait 1 flag 3            ; until the line engine has taken it
    page 0
    mov pc, y
syme:                       ; E = 11100
    set flag, 0            ; bit 0
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 0            ; bit 0
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 1            ; bit 1
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 1            ; bit 1
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 1            ; bit 1
    wait 1 flag 3            ; until the line engine has taken it
    page 0
    mov pc, y
symf:                       ; F = 11101
    set flag, 1            ; bit 1
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 0            ; bit 0
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 1            ; bit 1
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 1            ; bit 1
    wait 1 flag 3            ; until the line engine has taken it
    set flag, 1            ; bit 1
    wait 1 flag 3            ; until the line engine has taken it
    page 0
    mov pc, y
