.program i2c_tx
; I2C controller (write transfers), open drain.
; SDA = out_base = set_base = in_base (pin 0), SCL = side_base (pin 1).
; PIN_OUT stays 0; a pin is pulled low by setting its direction to 1.
; Side-set drives SCL's direction: side 1 = SCL low, side 0 = released.
; Config: set_count = 1, shift left (MSB first), no autopull.
;
; TX word (as written by the host, MSB first):
;   [15] START before the byte (a repeated START if a transfer is open;
;        from an idle bus a START is always sent)
;   [14:7] the byte, MSB first
;   [6] STOP after the byte's ACK slot
; The firmware inverts the word (pindir 1 = low) and sends the bits.
; RX: one word per byte, bit 0 = the ACK slot level (0 = ACK).
;
; One tick = CLKDIV + 1 clocks. A bit: SCL low 3 ticks (SDA changes one tick
; after SCL falls), SCL high 3 ticks (more if a target stretches SCL: the
; firmware waits for SCL to read high).
.side_set 1 pindirs
idle:                               ; bus free: SCL and SDA released
    pull                side 0
    mov osr, ~osr       side 0      ; pindir 1 = drive low
    out null, 1         side 0      ; the START flag: always START from idle
    jmp start           side 0 [3]  ; bus free time before START
held:                               ; inside a transfer: hold SCL low
    pull                side 1
    mov osr, ~osr       side 1
    out x, 1            side 1      ; x = !START
    jmp x--, byte       side 1
    set pindirs, 0      side 1 [1]  ; repeated START: release SDA,
    wait 1 pin 1        side 0 [2]  ; then SCL (setup time)
start:
    set pindirs, 1      side 0 [2]  ; SDA falls while SCL is high: START
byte:
    set y, 7            side 1      ; SCL falls
bit:
    out pindirs, 1      side 1 [1]  ; SDA = data bit while SCL is low
    wait 1 pin 1        side 0      ; release SCL; wait (clock stretching)
    jmp !y, ack         side 0
    jmp y--, bit        side 1      ; SCL falls
ack:
    nop                 side 1      ; SCL falls
    set pindirs, 0      side 1 [1]  ; release SDA for the target's ACK
    wait 1 pin 1        side 0
    in pins, 1          side 0      ; ACK slot level
    push noblock        side 0
    out x, 1            side 0      ; x = !STOP
    jmp x--, held       side 0
    nop                 side 1      ; STOP: SCL falls,
    set pindirs, 1      side 1 [1]  ; SDA low,
    wait 1 pin 1        side 0 [1]  ; SCL released,
    set pindirs, 0      side 0 [1]  ; SDA rises while SCL is high: STOP
    jmp idle            side 0
