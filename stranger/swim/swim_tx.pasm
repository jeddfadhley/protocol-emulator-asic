.program swim_tx
; SWIM host (controller) frame sender, low speed. Runs on engine 0.
; One tick = 1 SWIM clock = 6 clocks (CLKDIV = 5 at 50 MHz: 8.33 MHz, the
; STM8 HSI of 8 MHz + 4 %). A bit is 22 ticks, falling edge to falling edge:
;   '0' = 20 low + 2 high,   '1' = 2 low + 20 high.
; Open drain: PIN_OUT[SWIM] = 0; the program drives the direction
; (1 = pull low). The target pulls the same wire low for its ACK.
; Config: out_base = set_base = in_base = jmp_pin = SWIM, out_count = 1,
; set_count = 1, shift left (MSB first), crc_out, CRCPOLY = 0x8000 (a 1-bit
; CRC: CRC[15] is the running XOR of the bits sent with "out x, 1", i.e.
; the frame's parity).
;
; TX word: [15:12] number of data bits - 1 (2 for a command, 7 for a byte),
;          [11:...] the data bits, MSB first.
; The firmware adds the start bit (host: '0'), the parity bit, waits for
; the target's ACK and resends the frame on a NACK.

    wait 1 flag 0           ; engine 1 has sent the entry sequence
    wait 0 pin 0            ; the target's synchronization frame:
    wait 1 pin 0            ; low for 128 SWIM clocks, then idle
.wrap_target
frame:
    pull block
    mov isr, osr            ; keep a copy for a retransmission
retry:
    out y, 4                ; y = data bits - 1
    mov crc, null           ; parity = 0
    set pindirs, 1  [19]    ; start bit '0': 20 ticks low
    set pindirs, 0  [1]     ;                2 ticks high
bit:
    set pindirs, 1          ; t0: falling edge
    out x, 1                ; t1: x = next data bit (also fed to the parity)
    mov pindirs, ~x [17]    ; t2-t19: low for '0', released for '1'
    set pindirs, 0          ; t20: released
    jmp y--, bit            ; t21
    set pindirs, 1          ; parity bit, t0
    mov x, ::crc            ; t1: x[0] = CRC[15] = XOR of the data bits
    mov pindirs, ~x [17]    ; t2-t19
    set pindirs, 0  [1]     ; t20-t21, then the line stays released
    wait 0 pin 0            ; the target starts its ACK/NACK bit
    nop             [9]     ; to the middle of that bit
    jmp pin, acked          ; high in the middle: '1' = ACK
    wait 1 pin 0            ; '0' = NACK: wait for the end of the low part
    mov osr, isr    [3]     ; reload the frame
    jmp retry               ; and send it again
acked:
    wait 1 pin 0    [11]    ; let the ACK bit's 22 SWIM clocks pass
.wrap
