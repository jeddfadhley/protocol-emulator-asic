; MDIO (Clause 22) management frame transmitter, STA side.
; Engine 0, CLKDIV 1: one tick = 2 clocks = 40 ns at 50 MHz.
; MDC  = side-set pin 8 (uo_out[0]); every bit is 5 ticks low + 5 ticks high
;        = 200 ns + 200 ns = 400 ns (2.5 MHz).
; MDIO = pin 0, open drain: PIN_OUT[0] = 0, a 1 releases (OE = 0, pulled up),
;        a 0 drives low (OE = 1). OUT/SET/MOV write PINDIRS, so the firmware
;        inverts each field (mov osr, ~osr) before shifting it out.
; MDIO only changes on the tick MDC falls (200 ns setup before the rising
; edge, 200 ns hold after it).
; Host words, per message, in order: OP (0 = write, 1 = read), PHYAD (0-31),
; REGAD (0-31), and for a write DATA (0-65535).
.program mdio
.side_set 1
.wrap_target
top:
    pull block          side 0          ; OP word; idle here, MDC low, MDIO released
    mov y, osr          side 0          ; Y = 1 read, 0 write
    set x, 31           side 0
pre:                                    ; PRE: 32 ones
    set pindirs, 0      side 0 [4]
    jmp x--, pre        side 1 [4]
; ST bit 1: 0
    set pindirs, 1      side 0 [4]
    pull block          side 1          ; PHYAD
    mov osr, ~osr       side 1
    out null, 11        side 1 [2]
; ST bit 2: 1
    set pindirs, 0      side 0 [4]
    set x, 3            side 1 [4]
; OP bit 1: 1 for read, 0 for write (OE = ~Y)
    mov pindirs, ~y     side 0 [4]
    nop                 side 1 [4]
; OP bit 2: 0 for read, 1 for write (OE = Y)
    mov pindirs, y      side 0 [4]
    nop                 side 1 [4]
phy:                                    ; PHYAD bits 4..1
    out pindirs, 1      side 0 [4]
    jmp x--, phy        side 1 [4]
    out pindirs, 1      side 0 [4]      ; PHYAD bit 0
    pull block          side 1          ; REGAD
    mov osr, ~osr       side 1
    out null, 11        side 1
    set x, 3            side 1 [1]
reg:                                    ; REGAD bits 4..1
    out pindirs, 1      side 0 [4]
    jmp x--, reg        side 1 [4]
    out pindirs, 1      side 0 [4]      ; REGAD bit 0
    jmp !y, write       side 1 [4]
; read: release MDIO for TA (2 bits) and DATA (16 bits): 18 MDC cycles
    set pindirs, 0      side 0 [3]
    set x, 17           side 0
rd:
    nop                 side 1 [4]
    jmp x--, rd         side 0 [4]
    jmp top             side 0
write:
    set pindirs, 0      side 0 [4]      ; TA bit 1: 1 (released)
    pull block          side 1          ; DATA
    mov osr, ~osr       side 1
    set x, 15           side 1 [2]
    set pindirs, 1      side 0 [4]      ; TA bit 2: 0
    nop                 side 1 [4]
wd:                                     ; DATA bits 15..0
    out pindirs, 1      side 0 [4]
    jmp x--, wd         side 1 [4]
    set pindirs, 0      side 0 [4]      ; IDLE: release
.wrap
