.program usb_fs_rx
; USB full-speed (12 Mbit/s) receiver at 50 MHz, using the line helper
; (v5 stage 5, pe_line): NRZI decoding, bit unstuffing and SE0 in
; hardware, clock recovery from the data edges. 4.17 clocks per bit; the
; data loop is 3 instructions per bit.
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
hunt:
    wait 1 pin 0                  ; a 1 (idle J, or a SYNC still to come)
    wait 0 pin 0                  ; SYNC: its zeros
    wait 1 pin 0                  ; ...and its last bit, 1
    mov osr, pins                 ; RX_CLK now: the next bit toggles it
    out null, 1
    out x, 1
    jmp !x, pid_a
    set x, 3                      ; RX_CLK is 1: the next bit makes it 0
pid_b:                            ; the PID, 8 bits, outside the CRC
    wait 0 pin 1
    in pins, 1
    wait 1 pin 1
    in pins, 1
    jmp x--, pid_b
    mov crc, ~null                ; CRC-16 preset for the data
    jmp d_b
pid_a:
    set x, 3
pid_a1:
    wait 1 pin 1
    in pins, 1
    wait 0 pin 1
    in pins, 1
    jmp x--, pid_a1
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
