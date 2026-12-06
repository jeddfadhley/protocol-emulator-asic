.program eth_tx
; 10BASE-T Ethernet transmitter. Needs a 50 MHz clock and CLKDIV 0, so one
; bit is exactly 5 ticks (100 ns). Manchester code: each bit is sent as its
; inverse, then itself, so every bit has a transition in the middle; the
; receiving PHY locks onto those. Each half is exactly 2.5 ticks (50 ns): the
; mid-bit write is "late", so the pins change half a clock after it.
;
; Pins: OUT_BASE = SET_BASE = SIDE_BASE = TD+, with PINCFG.DIFF so TD- is
; always the inverse of TD+. Side-set drives the pair's direction: released
; (both wires idle, 0 V across the transformer) between frames.
;
; Frames come from the packet RAM by DMA: word 0 = number of bits - 1, then
; the bits (preamble, SFD, frame, FCS), LSB first, then one spare bit (read
; after the frame and dropped). See sw/pemu/eth.py.
; Config: OUT_RIGHT, AUTOPULL (threshold 16), TIMEOUT = link pulse tick - 2
; (see eth_tx_cfg), CRC register = link pulse divider (not used as a CRC).
;
; v5 fetch pipeline (docs/isa.md 2.1a): a taken jump costs 2 ticks, so the
; bit loop is a free .wrap loop of 5 one-tick instructions (t = ticks from
; the bit's first write): t0 first half, t1 count, t2 second half (late:
; pins at 2.5), t3 last-bit test, t4 next bit. The count is Y + ISR with
; ISR = 0xFFFF. The last bit's test is the only taken jump: its 2 ticks end
; the bit, so TP_IDL starts at t5 as before. Frame start (flag 0 seen to the
; first preamble write: 4 ticks), the 300 ns TP_IDL and the 100 ns link
; pulse are as in v4. Link pulse period: (divider + 1) x (TIMEOUT + 4) + 8
; ticks (each timeout costs TIMEOUT + 1 evaluations, the trap's delay tick
; and a 2-tick taken `jmp y--`), which eth_tx_cfg keeps at v4's
; (divider + 1) x (timeout + 2) + 8 by setting TIMEOUT = timeout - 2.
.pipelined
.side_set 1 pindirs
.trap link_pulse
    mov isr, ~null          side 0   ; ISR = 0xFFFF: adding it counts Y down
idle:
    wait 1 flag 0 timeout   side 0   ; host raises flag 0 when a frame is queued
    pull                    side 0   ; bit count - 1
    out y, 16               side 0
    out x, 1                side 0   ; first bit
    mov pins, ~x            side 1 [1]   ; t0-t1: first half of the first bit
.wrap_target
    mov pins, x late        side 1       ; t2: second half, from 2.5 ticks
    jmp !y, last            side 1       ; t3: that was the last bit (2 ticks)
    out x, 1                side 1       ; t4: next bit
    mov pins, ~x            side 1       ; t0: first half: inverted bit (2.5 ticks)
    mov y, y + isr          side 1       ; t1: one bit fewer to go
.wrap
last:
    set pins, 1             side 1 [14]  ; end of frame: 300 ns high (TP_IDL)
    mov y, crc              side 0       ; release the pair
    out x, 1                side 0       ; drop the spare bit (keeps the FIFO in step)
    jmp idle                side 0
link_pulse:                              ; a wait timed out: no frame yet
    jmp y--, idle           side 0
    mov y, crc              side 0
    set pins, 1             side 0
    nop                     side 1 [4]   ; 100 ns normal link pulse (NLP)
    jmp idle                side 0
