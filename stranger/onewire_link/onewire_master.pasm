.program onewire_master
; 1-Wire bus master (controller), link layer: reset/presence and write slots,
; standard and overdrive speed.
;
; Tick = 0.5 us: CLKDIV = 24 at 50 MHz (25 clocks per tick).
; Config: SET_BASE = JMP_PIN = bus pin (a uio pin, 0-7), SET_COUNT = 1,
;         OUT_RIGHT (LSB first), PIN_OUT bit of the bus pin = 0 (open drain:
;         set pindirs 1 pulls the bus low, 0 releases it to the pull-up).
;
; TX FIFO words (LSB first):
;   bit 0 = 1          bus reset + presence detect (the rest is ignored)
;   bit 0 = 0          write one byte: bits 8..1 = the byte (LSB first on the
;                      wire), bits 15..9 must be 0
;
; Event flags (shared, this engine only):
;   flag 0  set by a reset that saw a presence pulse: the next byte is the
;           ROM command
;   flag 1  overdrive speed: set when that ROM command is 0x3C (Overdrive
;           Skip ROM) or 0x69 (Overdrive Match ROM); a reset clears it
;
; Standard speed slot: 160 ticks (80 us). 1: low 15 ticks (7.5 us).
;                                         0: low 124 ticks (62 us).
; Overdrive slot:       22 ticks (11 us). 1: low 3 ticks (1.5 us).
;                                         0: low 12 ticks (6 us).
; Reset: low ~994 ticks (497 us), presence sampled 141 ticks (70.5 us)
; after release, then the bus is left high > 1100 ticks (> 550 us).

.wrap_target
top:
    pull block
    out x, 1
    jmp !x, data
; ---- reset pulse and presence detect
    clr flag, 1
    clr flag, 0
    set y, 30
    set pindirs, 1              ; bus low
rlow:
    jmp y--, rlow [31]          ; 31 x 32 ticks
    set pindirs, 0 [31]         ; release
    set y, 3
rw1:
    jmp y--, rw1 [26]           ; 4 x 27 ticks: ~70 us after release
    jmp pin, nopres             ; bus high: nobody answered
    set flag, 0                 ; presence: the ROM command comes next
nopres:
    set y, 31
rw2:
    jmp y--, rw2 [31]           ; 32 x 32 ticks: rest of the reset high time
    jmp top
; ---- a byte
data:
    skip flag 0
    jmp plain                   ; not the ROM command
    clr flag, 0                 ; the ROM command byte, sent at standard speed
    mov x, osr                  ; X = the byte
    mov isr, null
    set y, 15
    in y, 4
    in null, 2
    mov y, isr                  ; Y = 0x3C
    skip x!=y
    set flag, 1
    mov isr, null
    set y, 26
    in y, 5
    set y, 1
    in y, 2
    mov y, isr                  ; Y = 0x69
    skip x!=y
    set flag, 1
    jmp normal
plain:
    skip !flag 1
    jmp over
normal:
    set x, 7
nbit:
    out y, 1
    set pindirs, 1 [13]         ; slot start: bus low
    jmp !y, nzero
    set pindirs, 0 [31]         ; a 1: release after 15 ticks
    nop [31]
    nop [31]
    nop [31]
    jmp nnext [11]
nzero:
    set y, 3
nzl:
    jmp y--, nzl [26]           ; a 0: low 124 ticks in all
    set pindirs, 0 [30]
nnext:
    jmp x--, nbit [3]
    jmp top
over:
    set x, 7
obit:
    out y, 1
    set pindirs, 1 [1]          ; slot start: bus low
    jmp !y, ozero
    set pindirs, 0 [15]         ; a 1: release after 3 ticks
    jmp onext
ozero:
    nop [8]                     ; a 0: low 12 ticks
    set pindirs, 0 [7]
onext:
    jmp x--, obit
.wrap
