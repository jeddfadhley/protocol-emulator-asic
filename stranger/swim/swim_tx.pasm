.program swim_tx
; STM8 SWIM host (low speed) on one open-drain wire.
;
; One tick = one SWIM clock: CLKDIV = 5 at 50 MHz (120 ns, 8.33 MHz, close
; to the STM8's 8 MHz HSI). Every bit is 22 ticks (132 clocks, 2.64 us):
;   '0' = 20 ticks low, 2 high;   '1' = 2 ticks low, 20 high.
; The pin is open drain: PIN_OUT stays 0, the program drives the direction
; (1 = pull low), so the target can drive its ACK bit on the same wire.
; Config: out_base = set_base = in_base = jmp_pin = SWIM pin, out_count = 1,
; set_count = 1, shift left (MSB first), CRC_OUT on, CRCPOLY = 0x8000,
; TIMEOUT = ack timeout in ticks.
;
; The parity bit is computed here: CRCPOLY 0x8000 makes CRC[15] the running
; XOR of every bit sent by "out x, 1" (start bit 0 does not change it).
;
; TX word per frame: [15:12] n = number of data bits (3 for a command,
; 8 for a byte), [11] start bit (0 = host), [10:...] data MSB first.
; After the parity bit the wire is released and the target's ACK bit is
; awaited and sampled. Flags: 0 = a NACK was seen, 1 = no ACK at all.
.trap no_ack
.wrap_target
frame:
    pull block              ; line idle (released, pulled up)
    out y, 4                ; y = n: n + 1 passes (start bit + n data bits)
    mov crc, null           ; parity accumulator = 0
bitloop:
    set pindirs, 1          ; tick 0: falling edge
    out x, 1                ; tick 1: next bit (feeds the parity)
    mov pindirs, ~x  [17]   ; ticks 2-19: low for 0, released for 1
    set pindirs, 0          ; tick 20: released
    jmp y--, bitloop        ; tick 21
    set pindirs, 1          ; parity bit, tick 0
    mov x, ::crc            ; tick 1: CRC[15] (the parity) to X[0]
    mov pindirs, ~x  [17]   ; ticks 2-19
    set pindirs, 0          ; tick 20: release the wire for the target
    wait 0 pin 0 timeout    ; the target starts its ACK bit
    nop              [9]    ; sample about 70 clocks after its falling edge
    skip pin                ; high there: ACK ('1')
    set flag, 0             ; low: NACK ('0')
    wait 1 pin 0 timeout    ; end of the ACK bit's low part
    nop              [7]    ; let the ACK bit run its 22 ticks
.wrap
no_ack:
    set pindirs, 0          ; leave the wire released
    set flag, 1
    jmp frame
