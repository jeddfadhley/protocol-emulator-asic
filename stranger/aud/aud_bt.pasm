.program aud_bt
; AUD branch-trace transmitter (Renesas Advanced User Debugger), sending side.
; AUDCK on side-set, nAUDSYNC on the SET pin, AUDATA[3:0] on OUT_BASE..+3.
; The decoder samples on AUDCK rising edges; data/sync change while AUDCK is low.
;
; Per message the host pushes:
;   header word: [3:0] command nibble (8/9/A/B = 1/2/4/8 nibbles), [7:4] nibbles-1
;   then the address nibbles, least significant first, 4 per word (autopull).
; Config: out_right, autopull (thresh 16), out_count 4, set_count 1, Y = 3
; (the idle nibble sent with nAUDSYNC high after each address).
.side_set 1
.wrap_target
    pull            side 0      ; header (stalls with AUDCK low)
    out pins, 4     side 0      ; AUDATA = command nibble
    set pins, 1     side 0      ; nAUDSYNC = 1
    out x, 4        side 1      ; AUDCK rises: command latched; X = nibbles - 1
    out null, 8     side 0      ; empty the OSR so the first nibble autopulls
    set pins, 0     side 0      ; nAUDSYNC = 0
nib:
    out pins, 4     side 0      ; next address nibble (autopull every 4)
    jmp x--, nib    side 1      ; AUDCK rises: nibble latched
    set pins, 1     side 0      ; nAUDSYNC = 1
    mov pins, y     side 0      ; AUDATA = 3 (idle)
    nop             side 1      ; AUDCK rises: idle cycle ends the address
.wrap
