.program cjtag_oscan1
; IEEE 1149.7 (cJTAG) controller: escape, online activation (OScan1), then
; IR/DR scans as OScan1 packets (nTDI, TMS, TDO; three TCKC cycles each).
;
; Pins: TMSC = pin 0 (out_base = set_base = 0, counts 1; a GPIO with a
;       pull-up, released in every TDO slot), TCKC = side-set pin 8.
; Config: out_right, autopull at 16.
; TMSC only changes while TCKC is low (one tick after the falling edge),
; except for the escape sequence, which toggles it 6 times while TCKC is high.
;
; Host words, per scan:
;   header: [0] 1 = IR scan, 0 = DR scan; [15:1] n, the number of bits (>= 1)
;   then ceil(n / 16) data words, first bit to shift = bit 0 of the first word.
; The TAP path is made here: from Run-Test/Idle or Update-xR,
;   TMS 1, (1 for IR), 0, 0 -> Shift-xR; n data bits (TMS 1 on the last)
;   -> Exit1-xR; TMS 1 -> Update-xR.
.side_set 1

; ---------- start-up (once) ----------
    set pins, 0         side 0
    set pindirs, 1      side 0          ; drive TMSC low
    set y, 2            side 1 [1]      ; TCKC rising edge (TMS 0 in 4-wire view)
esc:                                    ; escape: 6 TMSC edges while TCKC is high
    set pins, 1         side 1 [1]
    set pins, 0         side 1 [1]
    jmp y--, esc        side 1
    ; X = 0x3100: the 12 OAC bits, first to send at bit 15:
    ; OAC 1100 (OScan1), EC 1000, CP 0000, each LSB first -> 0011 0001 0000
    set x, 24           side 0          ; TCKC falls
    mov x, x + x        side 0          ; 48
    set y, 1            side 0
    mov x, x + y        side 0          ; 49 = 0x31
    set y, 7            side 0
dbl:
    mov x, x + x        side 0
    jmp y--, dbl        side 0          ; 0x31 << 8 = 0x3100
    set y, 11           side 0          ; 12 bits
oac:
    skip xneg           side 0          ; TMSC = X[15], no glitch
    set pins, 0         side 0
    skip !xneg          side 0
    set pins, 1         side 0
    mov x, x + x        side 1 [1]      ; rising edge: the target samples the bit
    jmp y--, oac        side 0
    ; first OScan1 packet: Test-Logic-Reset -> Run-Test/Idle (TMS 0)
    set pins, 1         side 0          ; nTDI = 1
    nop                 side 1 [1]
    nop                 side 0
    set pins, 0         side 0          ; TMS = 0
    nop                 side 1 [1]
    nop                 side 0
    set pindirs, 0      side 0          ; TDO slot: release TMSC
    nop                 side 1 [1]

; ---------- one scan per pass ----------
.wrap_target
    pull                side 0          ; header (drops any unused data bits)
    out x, 1            side 0          ; x = IR
    set y, 2            side 0
    mov x, x + y        side 0          ; x = 2 or 3: x + 1 header packets
hdr:                                    ; TMS = (x >= 2): 1, (1,) 0, 0
    set pins, 1         side 0          ; nTDI = 1 (TDI 0), TMSC still released
    set pindirs, 1      side 0          ; drive it
    nop                 side 1 [1]      ; rising edge: nTDI
    skip x>=y           side 0          ; falling edge
    set pins, 0         side 0          ; TMS
    nop                 side 1 [1]      ; rising edge: TMS
    nop                 side 0
    set pindirs, 0      side 0          ; TDO slot: release
    jmp x--, hdr        side 1 [1]      ; rising edge: TDO
    out y, 15           side 0          ; y = n
data:                                   ; y = n .. 0: n data packets + Update
    set x, 0            side 0
    skip x==y           side 0          ; y = 0 (Update packet): TDI 0
    out x, 1            side 0          ; TDI
    mov pins, ~x        side 0          ; nTDI (TMSC released: no change yet)
    set pindirs, 1      side 0
    set x, 1            side 1 [1]      ; rising edge: nTDI
    skip x>=y           side 0          ; falling edge; TMS = (y <= 1)
    set x, 0            side 0
    mov pins, x         side 0          ; TMS
    nop                 side 1 [1]      ; rising edge: TMS
    nop                 side 0
    set pindirs, 0      side 0          ; TDO slot: release
    jmp y--, data       side 1 [1]      ; rising edge: TDO
.wrap
