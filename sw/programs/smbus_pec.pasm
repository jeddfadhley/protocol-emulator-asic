.program smbus_pec
; SMBus controller with Packet Error Checking: i2c_master's bus handling,
; plus the PEC (CRC-8, x^8 + x^2 + x + 1) computed on the chip by the CRC
; unit from every data bit seen on SDA, in both directions. Written after
; sign-off, to measure the edge of what fits (docs/new-protocols.md).
;
; The data bits are sampled with `in pins, 1`, which feeds the CRC
; (SHIFT.CRC_IN); the ACK bit is sampled with `in pins, 2` (SDA and SCL),
; which does not, so the PEC covers exactly the bytes, as SMBus requires.
; A START from idle clears the CRC; a repeated START does not.
; Writing: after the last data byte the host reads CRC[15:8] (the PEC) and
; sends it as the final byte. Reading: after the device's PEC byte the CRC
; register is 0 if the transfer was intact.
;
; Pins: SDA = in_base + 0 = out_base = set_base, SCL = in_base + 1 = side_base.
; Open drain, as i2c_master. Config: set_count = 1, shift left, TIMEOUT set,
; CRC_IN, CRCPOLY = 0x0700.
; TX words as i2c_master: [15] START, [14:7] ~data, [6] ~ack, [5] STOP.
; RX words: [9:2] data, [1] SCL (1), [0] ACK (0 = ACK).
.side_set 1 pindirs              ; side 1 holds SCL low, side 0 releases it
.define BUS_ERR 1
.trap bus_error
idle:
    pull                 side 0      ; bus free
    out x, 1             side 0      ; x = START flag
    jmp x--, fresh       side 0
    jmp byte             side 0
fresh:
    mov crc, null        side 0      ; a new transaction: clear the PEC
    jmp start_cond       side 0
rstart:
    set pindirs, 0       side 1 [3]  ; SCL low, release SDA
    wait 1 pin 1 timeout side 0 [3]  ; release SCL (honours stretching)
start_cond:
    set pindirs, 1       side 0 [3]  ; SDA falls while SCL is high: START
byte:
    set y, 7             side 1      ; SCL falls; 8 data bits
bit:
    out pindirs, 1       side 1 [3]  ; SDA changes one tick after SCL falls
    wait 1 pin 1 timeout side 0 [1]  ; release SCL, wait while stretched
    in pins, 1           side 0 [1]  ; sample SDA: feeds the PEC
    jmp y--, bit         side 1      ; SCL falls
    out pindirs, 1       side 1 [3]  ; ACK bit
    wait 1 pin 1 timeout side 0 [1]
    in pins, 2           side 0 [1]  ; ACK (2 bits wide: not fed to the PEC)
    push                 side 1      ; data + ACK to the host
    out x, 1             side 1      ; x = STOP flag
    jmp !x, next         side 1
    set pindirs, 1       side 1 [3]  ; SDA low
    wait 1 pin 1 timeout side 0 [3]  ; release SCL
    set pindirs, 0       side 0 [3]  ; SDA rises while SCL is high: STOP
    jmp idle             side 0
next:
    pull                 side 1      ; hold SCL low until the next byte
    out x, 1             side 1      ; START flag
    jmp !x, byte         side 1
    jmp rstart           side 1
bus_error:
    set pindirs, 0       side 0      ; release both lines
    mov isr, null        side 0
    set flag, BUS_ERR    side 0
    jmp idle             side 0
