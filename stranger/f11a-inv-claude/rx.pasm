; f11a STAIRCASE-RUNS receiver, engine 0, CLKDIV 0 (one tick = one sample).
;
; Config (handin.py): IN_BASE = 8 and JMP_PIN = 8 (ui_in[0] = LINE),
; autopush off, PUSH_THRESH = 8, shift left (MSB first), CRC_IN on,
; CRCPOLY = 0x0700 (CRC-8, poly 0x07, left-justified), CRC = 0,
; TIMEOUT = GAP_TIMEOUT (handin.py; calibrated so that a gap of 1000
; samples passes and 999 is an error). Flag 0 cleared by the host.
;
; Registers while digits are received:
;   H    (CRC_X) ~(time of the last edge + 3). Every digit edge is stamped
;        the same way, so the stamp sequence leaves the exact run length n
;        (in samples) in X.
;   V    (CRC) the CRC-8, fed by every `in ..., 1`
;   OSR  -U, U = round(S / 16)
;   ISR  the bits of the current byte (4 zero bits pad the N-1 header)
;   Y    digits still expected (set once N-1 is known)
;   flag 0: header (N-1) received
;
; A run of n samples is k units when (2k-1)U <= 2n < (2k+1)U.
;
; Output words (RX FIFO -> DMA -> packet RAM): N-1, d0 .. d(N-1), C, each
; a byte, then 0xFFFF for a message that passed every check, or
; 0xFFFF - code (code 1..7) for an error, after which the engine halts.

.program f11a_rx
.trap idle                      ; gap timeout expired: the gap is long enough

; ================= page 0: framing, staircase, end of message ==========
start:
    jmp pin, err_start          ; sample 0 must be low
idle:                           ; line low, no gap limit pending
    wait 1 pin 0                ; edge 1 (rising), tick T
    nop                         ; T+1
    mov osr, ~time              ; T+2: OSR = ~(T1 + 2)
    wait 0 pin 0                ; edge 2
    wait 1 pin 0                ; edge 3
    wait 0 pin 0                ; edge 4
    wait 1 pin 0                ; edge 5, tick T
    mov x, osr                  ; T+1
    mov x, x + time             ; T+2: x = T5 - T1 - 1 = S - 1
    mov crc, ~time              ; T+3: stamp (b = 3), into H below
    mov crc, crc swap
    mov crc, null               ; V = 0: CRC-8 initial value
    set y, 9
    mov x, x + y                ; S + 8
    mov isr, ::x
    in null, 4
    mov x, ::isr                ; U = (S + 8) >> 4
    mov y, ~x
    set x, 1
    mov x, x + y                ; -U
    mov osr, x
    mov isr, null
    in null, 4                  ; pad: N-1 fills a byte
    set y, 1                    ; the 2nd digit completes the header
    ljmp dloop

endpulse:                       ; the end pulse (6U, high) has fallen
    skip flag 0                 ; header must be complete ...
    jmp err_count
    jmp !y, endcnt              ; ... and every digit received
    jmp err_count
endcnt:
    wake flag 4                 ; engine 1: a run outside its window ...
    wait 1 flag 3               ; ... or every run in its window
    skip !flag 4
    jmp err_win
    skip flag 2                 ; engine 2 checked the staircase (S, 8-4-2-2)
    jmp err_stair
    mov x, crc
    jmp !x, crc_ok              ; CRC residue 0 <=> C matches
    jmp err_crc
crc_ok:
    mov isr, ~null
    push block                  ; 0xFFFF: message OK
    clr flag, 0
    clr flag, 2
    set flag, 1                 ; engine 2: on to the next staircase
    wait 1 pin 0 timeout        ; a rising edge before the timeout ...
    jmp err_gap                 ; ... comes less than 1000 samples after

err_start:
    set x, 1
    jmp err
err_gap:
    set x, 2
    jmp err
err_run:
    set x, 3
    jmp err
err_count:
    set x, 4
    jmp err
err_crc:
    set x, 5
    jmp err
err_stair:
    set x, 6
    jmp err
err_win:
    set x, 7
err:
    mov isr, ~x
    push block
halt:
    jmp halt
    nop

; ================= page 1: one run per pass ============================
dloop:
    wait any edge 0             ; tick T
    mov crc, crc swap           ; T+1: V = stamp, H = CRC-8
    mov x, crc                  ; T+2
    mov crc, ~time              ; T+3: new stamp
    mov x, x + time             ; T+4: x = n
    mov crc, crc swap           ; V = CRC-8, H = stamp
    mov x, x + x                ; 2n
    mov x, x + osr
    mov x, x + osr
    mov x, x + osr              ; 2n - 3U
    skip !xneg
    jmp err1                    ; < 1.5U
    mov x, x + osr
    mov x, x + osr              ; 2n - 5U
    skip !xneg
    jmp d0
    mov x, x + osr
    mov x, x + osr              ; 2n - 7U
    skip !xneg
    jmp d1
    mov x, x + osr
    mov x, x + osr              ; 2n - 9U
    skip !xneg
    jmp d2
    mov x, x + osr
    mov x, x + osr              ; 2n - 11U
    skip !xneg
    jmp d3
    mov x, x + osr
    mov x, x + osr              ; 2n - 13U
    skip xneg
    jmp err1                    ; >= 6.5U
    jmp pin, err1               ; a 6U run must be high (line now low)
    ljmp endpulse
d0: in null, 1
    in null, 1
    jmp fed
d1: in null, 1
    set x, 1
    in x, 1
    jmp fed
d2: set x, 1
    in x, 1
    in null, 1
    jmp fed
d3: set x, 1
    in x, 1
    in x, 1
fed:
    jmp y--, dpush
    skip !flag 0                ; Y ran out: the header, or a digit too many
    jmp err1
    set flag, 0
    mov x, isr                  ; N-1 (pad + 2 digits)
    mov y, x
    mov y, y + x
    mov y, y + y                ; 4(N-1)
    set x, 8
    mov y, y + x                ; 4N+4 digits: data and C
dpush:
    push iffull block           ; a byte every 8 bits
    jmp dloop
err1:
    ljmp err_run
