.program lin
; LIN 2.x responder (slave) node: cars' body electronics bus (window lifts,
; seats, mirrors). Written after the hardware was frozen.
;
; One wire, open drain: dominant = low, recessive = high (pull-up). The
; commander (master) sends a header: a break (>= 13 bits dominant), a
; break delimiter (>= 1 bit recessive), the sync byte 0x55 and the protected
; identifier (PID: 6-bit ID, parity bits P0 at [6], P1 at [7]). One node
; then answers with 1-8 data bytes and a checksum. Bytes are UART 8N1, LSB
; first.
;
; This node answers one PID: the 16-bit header it expects, 0x55 | PID << 8,
; is held in Y. Sync and PID are compared in one go, so a header with a bad
; sync byte, another ID, or the right ID with wrong parity bits does not
; match: the node stays silent and does not receive those frames.
; The break is found like DMX: a low longer than TIMEOUT while idle traps.
; Bytes from other frames (0x00 is 9 bits low) never reach it. A header
; byte with a low stop bit is (the start of) a new break: go and wait for it
; to end, so a header cut short does not lose the next one.
;
; Every header pushes one word, 0x55 | PID << 8 as received (noblock: a
; log for the host, dropped if nobody reads it).
; The response comes from the TX FIFO, one word per byte, normally fed by a
; TX DMA from the packet RAM: [7:0] = ~byte (1 drives the bus dominant),
; [8] = 1 on the last byte. The host builds the words, including the LIN 2.x
; enhanced checksum (inverted carry-add over PID + data), with
; pemu.more.lin.response_words. If the FIFO is empty when the header
; arrives, the node has no data and stays silent (the commander sees "no
; response"); words that are there are sent at most once.
; The response starts 1 bit after the PID's stop bit; bytes follow each
; other with 1/16 bit between them.
;
; One bit is 16 ticks. 19,200 baud: CLKDIV = 162 at 50 MHz (2608 clocks a
; bit, 19,172 baud, -0.15%; a LIN responder without baud sync must be within
; 1.5%). Data bits are sampled mid-bit from the start bit's falling edge.
; Pins: LIN (with a pull-up, or a LIN transceiver's RXD/TXD wired-AND) =
; in_base = out_base = set_base = jmp_pin. PIN_OUT stays 0.
; Config: set_count = 1, out_right, in_right, TIMEOUT = 174 (11 bits: LIN
; nodes must take 11 dominant bits as a break), Y = 0x55 | PID << 8.
.trap brk
.wrap_target
idle:
    wait 0 pin 0                ; the bus goes dominant ...
    wait 1 pin 0 timeout        ; ... and stays so longer than TIMEOUT: a break (trap)
    jmp idle
brk:
    wait 1 pin 0                ; the break delimiter
    mov isr, null
    wait 0 pin 0                ; the sync byte's start bit
    set x, 7        [23]        ; 24 ticks: the middle of bit 0
sync_bit:
    in pins, 1
    jmp x--, sync_bit [14]
    jmp pin, pid                ; the stop bit must be recessive ...
    jmp brk                     ; ... dominant: a break; wait for it to end
pid:
    wait 0 pin 0
    set x, 7        [23]
pid_bit:
    in pins, 1
    jmp x--, pid_bit [14]
    jmp pin, header
    jmp brk
header:
    mov x, isr                  ; 0x55 | PID << 8
    push noblock                ; log the header
    jmp x!=y, idle              ; not our header: stay silent
    skip txdata     [17]        ; response data loaded? (and wait: start 1 bit after the stop bit)
    jmp idle                    ; no: stay silent
send:
    pull                        ; [7:0] ~byte, [8] last
    set pindirs, 1  [14]        ; start bit: dominant
    set x, 7
tx_bit:
    out pindirs, 1  [14]        ; data bit (inverted: 1 = dominant)
    jmp x--, tx_bit
    set pindirs, 0  [13]        ; stop bit: recessive
    out x, 1                    ; X = last-byte flag
    jmp !x, send
.wrap
