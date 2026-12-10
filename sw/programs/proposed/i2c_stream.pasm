.program i2c_stream
; PROPOSED (not shipped): an I2C master whose pin timing no data can move.
; The host turns each transfer into a stream of bus symbols and the engine
; plays them at a fixed cadence: it never branches, so the timing tool does
; not flag it. Only clock stretching (a wait on SCL) and the host's FIFO
; timing can move an edge.
;
; Pins: SDA = out_base = in_base, SCL = out_base + 1 = in_base + 1 =
; set_base. Open drain: PIN_OUT stays 0, the program drives the direction
; (1 = pull low). Config: set_count = 1, out_count = 2, shift left,
; autopull with PULL_THRESH = 15, PUSH_THRESH = 5, TIMEOUT set.
;
; A symbol is 11 ticks plus any stretch: A1 (SCL and SDA from the stream,
; SDA normally unchanged), A2 one tick later (SDA from the stream), then
; SCL is released, the engine waits for it to be high, samples SDA and
; holds SCL high until the next A1. A symbol whose A1 pulls SCL low is a
; clock (SCL low 6 ticks, high 5); one whose A1 leaves SCL released keeps
; SCL high, so A2 can make a START (SDA falls) or a STOP (SDA rises).
; TX words (15 bits used, MSB first): 5 x [A2 SDA, A1 SCL, A1 SDA]; the A1
; field belongs to the next symbol, so a word boundary (and a late host)
; leaves SCL as A1 set it: low inside a transfer, released after a STOP.
; RX words: the 5 SDA samples of one TX word, the newest at bit 0. A full
; RX FIFO drops samples (non-blocking push); it never stops the bus.
; If SCL is held low for longer than TIMEOUT, both lines are released,
; flag 1 is set, the rest of the TX word is dropped and the stream goes on.
; Encoder and decoder: scratch adapter in the even-timing branch report.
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
