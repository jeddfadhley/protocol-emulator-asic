.program usb_host_rx
; USB full-speed host, receive side (engine 1). The transmit side is
; usb_host_tx.pasm on engine 0 (same folder); the host-side code is sw/pemu/usbmidi.py.
; Written after the hardware was frozen (firmware only). Untested on hardware.
;
; usb_fs_rx.pasm with three changes for a host:
;  - it listens only when the transmitter raises flag 2 (after the host's own
;    token or data packet has left), so the capture holds the device's
;    replies and not the host's packets;
;  - a DATA packet whose CRC-16 checks raises flag 3 at once, 3 instructions
;    after the SE0 of its end of packet is seen: the transmitter answers ACK
;    on that flag, inside the turnaround time. A NAK, a STALL or data with a
;    bad CRC leaves the flag alone, so no ACK is sent;
;  - if no packet starts within TIMEOUT ticks (18 bit times after the host's
;    end of packet), it reports "no reply" and goes back to waiting.
;
; 50 MHz, CLKDIV 0. The line decoder (LINECFG.EN) does NRZI, bit unstuffing,
; SE0 and clock recovery: RX_PIN = D+, D- = RX_PIN + 1, NRZI, STUFF 6, ONES,
; SE0; BITINC 15729 (12.000 Mbit/s), SAMPLE 0x80.
; Pins (engine view): IN_BASE = 12, so `pins` bit 0 = RX_BIT and bit 1 =
; RX_CLK (toggles once per bit or event); JMP_PIN = 14 = RX_EVT.
; Config: IN_RIGHT, OUT_RIGHT, AUTOPUSH 8 (one byte per word, in bits 15:8),
; CRC_IN, CRCPOLY 0x8005, Y = 0x800D (the CRC-16 residue), TIMEOUT 75.
; Words per reply (RX DMA ring over the packet RAM): the bytes after SYNC
; (PID first), one per word in bits 15:8, then a status word:
;   0xFFFF  the CRC-16 over the bytes after the PID checks (flag 3 was raised)
;   0x001F  it does not (handshakes have none; or damaged data)
;   0x0001  no reply
.define LISTEN 2
.define GOOD 3
.trap silent
gate:
    wait 1 flag LISTEN            ; the transmitter has released the bus
hunt:
    wait 1 pin 0 timeout          ; a 1: idle J
    wait 0 pin 0 timeout          ; SYNC: its zeros
    wait 1 pin 0 timeout          ; ...and its last bit, 1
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
d_a:
    wait 1 pin 1                  ; the next bit (or event)
    jmp pin, eop                  ; SE0: the end of the packet
    in pins, 1                    ; the bit (into the CRC; a byte autopushes)
d_b:
    wait 0 pin 1
    jmp pin, eop
    in pins, 1
    jmp d_a
eop:
    mov x, crc
    jmp x!=y, bad
    set flag, GOOD                ; good data: the transmitter sends ACK
    mov x, ~null                  ; 0xFFFF
    jmp report
silent:                           ; trap: nothing started in time
    set x, 1                      ; 0x0001
    jmp report
bad:
    set x, 31                     ; 0x001F
report:
    mov isr, null                 ; drop bits of an unfinished byte
    in x, 16                      ; the status word (autopush)
    jmp gate
