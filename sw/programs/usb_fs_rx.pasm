.program usb_fs_rx
.pipelined
; USB full-speed (12 Mbit/s) receiver at 50 MHz, using the line helper
; (v5 stage 5, pe_line): NRZI decoding, bit unstuffing and SE0 in
; hardware, clock recovery from the data edges. 4.17 clocks per bit; the
; data loop is 3 clocks per bit: the event JMP targets the cached EOP word.
; After SYNC's last bit (t0), the uncached PID branch takes two clocks on
; either outcome, and PID bit 0 is read at t7. Each path reads its first
; and last PID bits outside its counting loop, so it reaches the data
; loop's first WAIT within four clocks of the last PID bit.
;
; Pins (the engine's view with LINECFG.EN): IN_BASE = 12, so `pins` bit 0
; is RX_BIT and bit 1 RX_CLK, which toggles once per bit or event;
; JMP_PIN = 14 is RX_EVT (here: the SE0 of the end of packet).
; LINECFG: RX_PIN = D+, EN, NRZI, STUFF 6, ONES, SE0 (D- on RX_PIN + 1);
; BITINC 15729, SAMPLE 0x80. Config: IN_RIGHT, AUTOPUSH (8: one byte per
; word, in bits 15:8), CRC_IN, CRCPOLY 0x8005, Y = 0x800D (the CRC-16
; residue), OUT_RIGHT. Words per packet: the bytes after SYNC (PID first),
; one per word in bits 15:8 (bits 7:0 are 0), then a status word: 0xFFFF
; when the CRC-16 over the bytes after the PID checks, 0x001F when it does
; not (token and handshake packets have none). Event flag 2 is raised.
.trap eop
hunt:
    wait 1 pin 0                  ; a 1 (idle J, or a SYNC still to come)
    wait 0 pin 0                  ; SYNC: its zeros
    wait 1 pin 0                  ; ...and its last bit, 1 (t0)
    mov osr, pins                 ; RX_CLK now: the next bit toggles it
    out null, 1
    out x, 1
    jmp !x, pid_a                 ; t4-t5 on either outcome
    wait 0 pin 1                  ; t6
    in pins, 1                    ; t7: PID bit 0 (the PID is outside the CRC)
    set x, 2
pid_b:                            ; PID bits 1-6
    wait 1 pin 1
    in pins, 1
    wait 0 pin 1
    in pins, 1
    jmp x--, pid_b
    wait 1 pin 1
    in pins, 1                    ; PID bit 7
    mov crc, ~null                ; CRC-16 preset for the data
    jmp d_b                       ; 2 ticks
pid_a:
    wait 1 pin 1                  ; t6
    in pins, 1                    ; t7: PID bit 0
    set x, 2
pid_a1:                           ; PID bits 1-6
    wait 0 pin 1
    in pins, 1
    wait 1 pin 1
    in pins, 1
    jmp x--, pid_a1
    wait 0 pin 1
    in pins, 1                    ; PID bit 7
    mov crc, ~null
.wrap_target
d_a:
    wait 1 pin 1                  ; the next bit (or event)
    jmp pin, eop                  ; SE0: the end of the packet
    in pins, 1                    ; the bit (into the CRC; a byte autopushes)
d_b:
    wait 0 pin 1
    jmp pin, eop
    in pins, 1
.wrap
eop:
    mov x, crc
    jmp x!=y, bad
    mov x, ~null                  ; 0xFFFF: CRC-16 good
    jmp report
bad:
    set x, 31                     ; 0x001F: no good CRC-16
report:
    in x, 16                      ; the status word (autopush)
    set flag, 2
    jmp hunt
