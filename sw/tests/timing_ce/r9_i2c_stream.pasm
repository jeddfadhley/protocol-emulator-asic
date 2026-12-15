.program i2c_stream_r9
; Judge 3, round 9 (CE-R9-1): the shipped i2c_stream (sw/programs/i2c_stream.pasm,
; code unchanged). `out pindirs, 2` drives SCL's direction from the TX word, then
; `wait 1 pin 1` waits for SCL high. A clock symbol releases SCL one tick before the
; wait, a START/STOP symbol leaves it high, so through the open-drain bus (the
; synchroniser and the rise time) the TX data moves later edges. Flagged since round 9.
; timing-config: autopull,pull_thresh=15,push_thresh=5
.define BUS_ERR 1
.trap bus_error
.wrap_target
symbol:
    out pindirs, 1      [4]     ; A2: SDA (autopulls at a word boundary)
    set pindirs, 0              ; release SCL
    wait 1 pin 1 timeout [1]    ; SCL high (stretching waits here)
    in pins, 1                  ; sample SDA
    push iffull noblock         ; every 5 samples
    out pindirs, 2              ; A1: SCL and SDA
.wrap
bus_error:
    mov pindirs, null           ; release both lines
    set flag, BUS_ERR
    out null, 16                ; drop the rest of the word
    jmp symbol
