.program jtag
; JTAG (IEEE 1149.1) controller: TAP navigation and IR/DR scans in firmware.
; Pins: TDI = out_base (out_count 1), TMS = set_base (set_count 1),
;       TCK = side_base, TDO = in_base.
; Config: out_right, in_right, autopull at 16, autopush at 16.
;
; At start: 5 TCK cycles with TMS = 1 (Test-Logic-Reset), then one with
; TMS = 0 (Run-Test/Idle). Then, per command word:
;   [0] 1 = IR scan, 0 = DR scan; [15:1] n - 1 (n = 1 .. 32768 bits)
;   followed by ceil(n / 16) data words, TDI bits LSB first.
; From Run-Test/Idle: TMS 1 (Select-DR) [1 (Select-IR)] 0 (Capture) 0 (Shift),
; n bits with TMS = 0 except the last (TMS = 1 -> Exit1), then TMS 1 (Update),
; TMS 0 (Run-Test/Idle).
; TDO is sampled at each shifting rising edge (the target changed it at the
; falling edge before). RX gets floor(n / 16) + 1 words; the last holds the
; final n mod 16 bits in its top bits.
; TCK idles low. Each TCK cycle is 4-5 ticks (low 2-3, high 2).
.side_set 1
    set pins, 1      side 0        ; TMS = 1
    set x, 4         side 0
reset:
    nop              side 1 [1]    ; 5 rising edges with TMS = 1
    jmp x--, reset   side 0 [1]
    set pins, 0      side 0 [1]    ; TMS = 0
    nop              side 1 [1]    ; -> Run-Test/Idle
.wrap_target
cmd:
    pull             side 0        ; command word (TCK low while waiting)
    out y, 1         side 0        ; y = 1: IR scan
    out x, 15        side 0        ; x = n - 1; OSR now empty: next OUT autopulls
    set pins, 1      side 0 [1]    ; TMS = 1
    nop              side 1 [1]    ; Run-Test/Idle -> Select-DR-Scan
    jmp !y, capture  side 0 [1]
    nop              side 1 [1]    ; Select-DR-Scan -> Select-IR-Scan
capture:
    set pins, 0      side 0 [1]    ; TMS = 0
    nop              side 1 [1]    ; -> Capture
    set y, 0         side 0 [1]    ; y = 0 for the last-bit test
    nop              side 1 [1]    ; -> Shift
shift:
    out pins, 1      side 0        ; TCK falls, TDI = next bit
    skip x!=y        side 0
    set pins, 1      side 0        ; last bit: TMS = 1 (cancelled otherwise)
    in pins, 1       side 1        ; TCK rises: the target shifts; sample TDO
    jmp x--, shift   side 1
    nop              side 0 [1]    ; Exit1, TMS still 1
    nop              side 1 [1]    ; -> Update (the decoder reports the scan)
    set pins, 0      side 0 [1]    ; TMS = 0
    nop              side 1 [1]    ; -> Run-Test/Idle
    push             side 0        ; the last, partial TDO word
.wrap
