.program hdlc_tx
.pipelined
; HDLC / PPP-style synchronous framing transmitter (ISO 13239), clock + data
; (NRZ, not NRZI). Written after the hardware was frozen: firmware only.
;
; A frame is: flag 0x7E, the payload, a 16-bit FCS, flag 0x7E. Between the
; flags, after any five 1 bits in a row a 0 is inserted (bit stuffing), so a
; flag never appears inside a frame. Bytes go LSB first. The FCS is
; CRC-16/X.25 (polynomial 0x1021 reflected, preset 0xFFFF, inverted), sent
; least significant bit first, made by the engine's CRC unit as the bits go
; out. Between frames the line carries flags (interframe fill).
;
; Firmware does the stuffing, the FCS and the flags; the host only queues
; payload bytes. Like a Zilog SCC, the frame ends when the TX FIFO runs
; empty at a byte boundary ("transmit underrun"): the FCS and the closing
; flag follow at once. So a frame must be fed without gaps: put it in the
; packet RAM and start DMA (it keeps 4 bytes queued), or write at most 4
; bytes. Flag 1 (DONE) is raised when the FCS has gone out; queue the next
; frame only after that.
;
; One bit is 20 ticks: clock low for 10 (the data changes 1 tick after the
; falling edge), high for 10 (the receiver samples on the rising edge).
; Stuff bits and every byte boundary keep the same period. At 50 MHz:
; CLKDIV = 0: 2.5 Mbit/s, 4: 500 kbit/s, 38: 64.1 kbit/s, 2603: 960 bit/s.
; Timing under the v5 fetch pipeline (docs/isa.md 2.1a): every jump has a
; delay of 1 or more, so it takes 1 + delay ticks taken or not, at every
; CLKDIV, and the counts in the comments (L1-L10 low, H1-H10 high) hold
; everywhere. The flag loop and the end of a frame return through `.wrap`
; or fall through, which is free.
; Pins: DATA = out_base = set_base, CLK = side_base (side-set 1).
; Config: out_count = 1, set_count = 1, out_right, PULL_THRESH = 16 (no
; autopull), CRC_OUT, CRCPOLY = 0x1021, X = 0x7E7E (two flags; kept in ISR).
; TX words: one payload byte per word, in bits [15:8].
; Y counts the 1s still allowed before a stuff bit, minus 1 (4 after a 0).
.define FCS 0                   ; event flag: the FCS is being sent
.define DONE 1                  ; event flag: a frame is complete (host clears it)
.side_set 1
    mov isr, x          side 0          ; the flag pattern, 0x7E7E
    mov osr, isr        side 0
.wrap_target
fbit:                                   ; flags: 16 bits, no stuffing
    out x, 1            side 0          ; L1: falling edge (CRC_OUT feeds it: ignored)
    mov pins, x         side 0          ; L2
    mov crc, ~null      side 0          ; L3: preset 0xFFFF, ready for a frame
    set y, 4            side 0 [6]      ; L4-L10: five 1s allowed before a stuff bit
    jmp !osre, fmore    side 1 [1]      ; H1-H2: rising edge
    skip txdata         side 1          ; H3
    jmp idle            side 1 [1]      ; H4-H5: nothing queued: more flags
    pull                side 1          ; H6: the first byte of a frame
    out null, 8         side 1          ; H7: the byte moves to OSR[7:0]
    jmp bit             side 1 [2]      ; H8-H10
idle:
    mov osr, isr        side 1          ; H6
    jmp fbit            side 1 [3]      ; H7-H10
fmore:
    jmp fbit            side 1 [7]      ; H3-H10
fcs:
    mov x, ~crc         side 1          ; H7: ~CRC, MSB first = the X.25 FCS, LSB first
    mov osr, ::x        side 1          ; H8: reversed, for the LSB-first shifter
    set flag, FCS       side 1 [1]      ; H9-H10, then on into bit
bit:                                    ; payload and FCS bits
    out x, 1            side 0          ; L1: the next bit (CRC_OUT feeds it)
    mov pins, x         side 0          ; L2
    skip xodd           side 0          ; L3
    set y, 5            side 0          ; L4: a 0 restarts the count of 1s
    jmp y--, nostuff    side 0 [1]      ; L5-L6: not taken after the fifth 1 in a row
    set y, 4            side 0 [3]      ; L7-L10: stuff a 0
    nop                 side 1 [9]      ; H1-H10 of the fifth 1
    nop                 side 0          ; L1
    set pins, 0         side 0 [4]      ; L2-L6: the stuffed 0
nostuff:
    jmp !osre, bmore    side 0 [3]      ; L7-L10
    skip !flag FCS      side 1          ; H1: the byte is done
    jmp fcs_done        side 1 [1]      ; H2-H3
    skip txdata         side 1          ; H4
    jmp fcs             side 1 [1]      ; H5-H6: FIFO empty: the payload has ended
    pull                side 1          ; H7
    out null, 8         side 1          ; H8
    jmp bit             side 1 [1]      ; H9-H10
bmore:
    jmp bit             side 1 [9]      ; H1-H10
fcs_done:
    clr flag, FCS       side 1          ; H4
    set flag, DONE      side 1          ; H5
    mov osr, isr        side 1 [4]      ; H6-H10: the closing flags
.wrap
