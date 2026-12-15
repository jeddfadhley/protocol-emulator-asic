.program i2c_stream
; I2C master that plays bus symbols at a fixed cadence (the main I2C program
; is i2c_master; this one takes a different host format).
; The host turns each transfer into a stream of bus symbols and the engine
; plays them without branching. Clock stretching (a wait on SCL), the host's
; FIFO timing and the data can move an edge: the data writes SCL's
; direction, and the wait reads SCL back through the synchroniser and the
; bus's rise time. A clock symbol releases SCL one tick before the wait; a
; START or STOP symbol leaves it high. So the wait ends later for a clock
; symbol when the rise plus 2 clocks is longer than a tick (at CLKDIV 0 or
; 1, or at the bus's maximum rise time). The timing tool flags this wait.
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
; SCL period: 11 * (CLKDIV + 1) clocks plus any stretch and plus the wait
; for SCL to read high (13 ticks at CLKDIV 0, 12 at CLKDIV 1); for a bus maximum
; f_SCL, CLKDIV = ceil(f_clk / (11 * f_SCL)) - 1 (50 MHz: 45 for 100 kHz,
; 11 for 400 kHz).
; If SCL is held low for longer than TIMEOUT, both lines are released,
; flag 1 is set, the rest of the TX word is dropped and the stream goes on.
; Encoder and decoder: sw/pemu/i2c_stream.py.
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
