; Microwire controller for a 93LC46B (x16), engine 0, CLKDIV 49: 1 tick = 1 us.
; Pins: SET base 8 count 3 (bit0 CS, bit1 SK, bit2 DI); OUT base 10 count 1 (DI);
;       side-set 1 bit at base 9 (SK). Side-set wins over the SET's own SK bit.
; SK cell: DI changes as SK falls (SK low 1 tick), SK high 1 tick: 2 us period.
;
; Host word 0 (MSB first): [15:12] command index, [11:6] addr, [5:3] words.
;   index 2 EWEN, 3 EWDS, 4 ERAL, 5 WRAL, 6 ERASE, 7 WRITE, 8 READ
;   (the order of the task sheet; `out pc, 4` jumps to that word).
; Host word 1 (WRITE, WRAL only): the 16 data bits.
; Event flag 0 = "writes enabled" (set by EWEN, cleared by EWDS): the firmware
; waits the erase/write cycle only when the device will really be busy.
; Two pages: page 0 decodes and sends the 9-bit header; page 1 (reached with
; `page 1` + `mov pc, y`, Y = a word of page 1's table) does the rest.
.program microwire
.side_set 1
.define K_NONE  0
.define K_D6    1
.define K_D15   2
.define K_W6    3
.define K_READ  4

; ================= page 0 =================
.wrap_target
main:                           ; word 0 (restart lands here)
    pull block      side 0
    out pc, 4       side 0      ; to word 2..8
    jmp c_ewen      side 0      ; 2
    jmp c_ewds      side 0      ; 3
    jmp c_eral      side 0      ; 4
    jmp c_wral      side 0      ; 5
    jmp c_erase     side 0      ; 6
    jmp c_write     side 0      ; 7
    jmp c_read      side 0      ; 8

; ISR collects 16 bits: the header (start bit, opcode, address) first, so a
; full shift leaves it left-justified; nothing older survives 16 bits of IN.
c_ewen:                         ; 1 00 11 0000
    set flag, 0     side 0
    set x, 19       side 0
    jmp special     side 0
c_ewds:                         ; 1 00 00 0000
    clr flag, 0     side 0
    set x, 16       side 0
    jmp special     side 0
c_eral:                         ; 1 00 10 0000
    set y, K_W6     side 0
    set x, 18       side 0
    jmp special2    side 0
c_wral:                         ; 1 00 01 0000, then D15..D0
    set y, K_D15    side 0
    set x, 17       side 0
    jmp special2    side 0
c_erase:                        ; 1 11 A5..A0
    set y, K_W6     side 0
    set x, 7        side 0
    jmp addressed   side 0
c_write:                        ; 1 01 A5..A0, then D15..D0
    set y, K_D6     side 0
    set x, 5        side 0
    jmp addressed   side 0
c_read:                         ; 1 10 A5..A0, then 16 x words clocks
    set y, K_READ   side 0
    set x, 6        side 0
    jmp addressed   side 0

special:
    set y, K_NONE   side 0
special2:
    in x, 5         side 0      ; start bit, 00, 2 opcode-extension bits
    in null, 11     side 0      ; 4 address X bits (sent as 0) + 7 padding
    jmp hdr         side 0
addressed:
    in x, 3         side 0      ; start bit + 2 opcode bits
    out x, 6        side 0      ; A5..A0 from the host word
    in x, 6         side 0
    out x, 3        side 0      ; READ word count (0 for the others)
    in x, 3         side 0
    in null, 4      side 0      ; 3 + 6 + 3 + 4 = 16
hdr:
    mov osr, isr    side 0
    set x, 8        side 0
    set pins, 1     side 0      ; CS rises; SK low, DI low
hb: out pins, 1     side 0      ; DI = next bit while SK is low
    jmp x--, hb     side 1      ; SK high: the EEPROM samples DI on this rise
    page 1          side 0      ; SK falls
    mov pc, y       side 0      ; to page 1's table

; ================= page 1 =================
; padding so that page 1's table starts at word 64 (checked by handin.py)
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
table2:
    jmp fin         side 0      ; K_NONE: EWEN, EWDS
    jmp p_d6        side 0      ; K_D6:   WRITE data, then 6 ms
    jmp p_d15       side 0      ; K_D15:  WRAL data, then 15 ms
    jmp p_w6        side 0      ; K_W6:   ERASE, ERAL: 6 ms
    jmp p_read      side 0      ; K_READ

p_read:
    out x, 3        side 0      ; X = words (1-4)
    jmp x--, rw     side 0      ; always taken (X >= 1): X = words - 1
rw: set y, 15       side 0
rb: set pins, 1     side 0      ; SK low, DI low, CS high
    jmp y--, rb     side 1      ; SK high
    jmp x--, rw     side 0      ; SK low; 16 clocks per word, `words` times
    jmp fin         side 0

p_d6:
    set y, 11       side 0      ; wait 12 x 514 = 6168 ticks
    jmp pdata       side 0
p_d15:
    set y, 29       side 0      ; wait 30 x 514 = 15420 ticks
pdata:
    pull block      side 0      ; the data word (already in the FIFO)
    set x, 15       side 0
db: out pins, 1     side 0
    jmp x--, db     side 1
    jmp csfall      side 0      ; SK low one tick before CS falls

p_w6:
    set y, 11       side 0      ; SK has been low since `page 1`
csfall:
    set pins, 0     side 0      ; CS falls: the erase/write cycle starts here
    skip flag 0     side 0      ; writes enabled: the device is busy, so wait
    jmp fin         side 0
bo: set x, 31       side 0
bi: jmp x--, bi     side 0 [15] ; 32 x 16 = 512 ticks
    jmp y--, bo     side 0
fin:
    set pins, 0     side 0      ; CS falls (SK already low); a no-op after a wait
.wrap                           ; back to main (word 0)
