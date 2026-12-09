.program cjtag_oscan1
; IEEE 1149.7 (cJTAG) controller: brings the target from standard 4-wire
; mode into OScan1 (escape + online activation code), then runs whole IR and
; DR scans from Run-Test/Idle. The engine makes every TCKC edge, every
; TMSC level, the escape, the OAC/EC/CP code, the nTDI inversion, the TMS
; path of each scan and the release of TMSC for the target's TDO bit.
;
; Pins: TCKC = side-set pin (side_base), TMSC = set_base = out_base
; (set_count 1, out_count 1). Both are uio pins with PIN_OE set by the
; host; TMSC is released (pindirs 0) during each TDO slot.
; Config: out_right, autopull at 16 (pull_thresh 16), CLKDIV free.
;
; Host words: a command (bit 15 = 1 for an IR scan, 0 for DR; bits 14:0 =
; n - 1, n = number of bits), then ceil(n / 16) data words, LSB first: the
; first bit shifted is bit 0 of the first word.
;
; TMSC only changes while TCKC is low, and never in the same clock as a
; TCKC edge, except during the escape (TCKC high, 6 TMSC edges).
; Registers: X = bits left, Y = return address of the packet subroutine,
; ISR bit 0 = the TDI bit of the next packet, OSR = data.
.side_set 1
; Return addresses for `set y` (the assembler's SET takes numbers, not
; labels; attempt.py checks these against the labels):
.define R_TRAIL 1
.define R_T2 4
.define R_IDLE 6
.define R_DR 13
.define R_D1 15
.define R_D2 17
.define R_SHIFT 19

    jmp init            side 0      ; (start-up code at the end)
trail:
    mov isr, null       side 0
    set y, R_T2           side 0
    jmp pkt_t1          side 0      ; -> Update
t2:
    set y, R_IDLE         side 0
    jmp pkt_t0          side 0      ; -> Run-Test/Idle

idle:
    pull                side 0      ; command (TCKC parked low)
    out x, 15           side 0      ; X = n - 1
    out y, 1            side 0      ; Y = IR flag
    mov isr, null       side 0      ; TDI 0 in the path packets
    jmp !y, dr          side 0
    set y, R_DR           side 0
    jmp pkt_t1          side 0      ; Run-Test/Idle -> Select-DR-Scan
dr:                                 ; (IR: Select-DR -> Select-IR)
    set y, R_D1           side 0
    jmp pkt_t1          side 0      ; -> Select-DR (IR: -> Select-IR)
d1:
    set y, R_D2           side 0
    jmp pkt_t0          side 0      ; -> Capture
d2:
    set y, R_SHIFT        side 0
    jmp pkt_t0          side 0      ; -> Shift
shift:
    out isr, 1          side 0      ; next TDI bit (autopull)
    set y, R_SHIFT        side 0
    jmp x--, pkt_t0     side 0      ; not the last bit: TMS 0, stay in Shift
    set y, R_TRAIL        side 0
    jmp pkt_t1          side 0      ; last bit: TMS 1 -> Exit1
    ; ---- one OScan1 packet (nTDI, TMS, TDO); entered and left with TCKC low
pkt_t0:
    mov pins, ~isr      side 0 [1]  ; nTDI
    nop                 side 1 [3]  ; TCKC rises
    nop                 side 0 [1]  ; TCKC falls
    set pins, 0         side 0 [1]  ; TMS = 0
    jmp tdo             side 1 [3]  ; TCKC rises
pkt_t1:
    mov pins, ~isr      side 0 [1]  ; nTDI
    nop                 side 1 [3]  ; TCKC rises
    nop                 side 0 [1]  ; TCKC falls
    set pins, 1         side 0 [1]  ; TMS = 1
    nop                 side 1 [3]  ; TCKC rises
tdo:
    nop                 side 0 [1]  ; TCKC falls
    set pindirs, 0      side 0 [1]  ; release TMSC: the target's TDO slot
    nop                 side 1 [3]  ; TCKC rises (TDO bit)
    nop                 side 0 [1]  ; TCKC falls
    set pindirs, 1      side 0      ; drive TMSC again
    mov pc, y           side 0      ; return

init:
    ; ---- escape: one rising edge, then 6 TMSC edges while TCKC is high
    set pins, 0         side 0 [3]
    set y, 2            side 1 [3]  ; TCKC rises (4-wire mode, TMS = 0)
esc:
    set pins, 1         side 1 [1]
    set pins, 0         side 1 [1]
    jmp y--, esc        side 1 [1]  ; 3 passes: 6 edges
    ; ---- OAC 1100, EC 1000, CP 0000, each LSB first: 0x08C, 12 bits
    set x, 17           side 0      ; TCKC falls: escape ends (6 edges = select)
    in x, 5             side 0
    set x, 4            side 0
    in x, 3             side 0      ; ISR = 0b10001100
    mov osr, isr        side 0
    set y, 11           side 0
oac:
    out pins, 1         side 0 [1]  ; TMSC = next code bit, TCKC low
    nop                 side 1 [3]  ; TCKC rises
    jmp y--, oac        side 0 [1]  ; TCKC falls
    ; ---- first OScan1 packet: TMS 0, Test-Logic-Reset -> Run-Test/Idle
    mov isr, null       side 0
    set y, R_IDLE         side 0
    jmp pkt_t0          side 0
