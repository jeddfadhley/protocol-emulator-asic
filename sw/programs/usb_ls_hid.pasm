.program usb_ls_hid
; USB low-speed HID keyboard: usb_ls_dev (endpoint 0) plus an interrupt IN
; endpoint 1 for key reports. Only the token check, the PID handlers and the
; IN decision differ from usb_ls_dev; receive, turnaround and transmit are
; the same code, and the PID table and the send loops start at the same
; words (sw/tests/test_usbhid.py, test_program_layout).
; Endpoint 1: the CRC preset P for address A also makes a correct token to
; endpoint 1 at A leave one fixed residue, 0x8623, for every A (the CRC is
; affine; sw/tests/test_usbhid.py checks it), so an IN to endpoint 1 costs
; one more compare, against RAM 7, read into RDQ while the token arrives.
; For a SETUP or OUT, RDQ is RAM 1 (0x800D) instead, which the first compare
; has already ruled out, so only an IN can match endpoint 1.
; Flag 6 (host sets and clears): the staged packet is endpoint 1's. An IN to
; endpoint 0 then gets NAK; an IN to endpoint 1 gets NAK unless flag 6 is
; set, a packet is staged, and no SETUP is pending (flag 0). Host contract:
; sw/pemu/usbhid.py; docs/usb-device.md, "HID keyboard".
;
; As in usb_ls_dev, the engine makes every real-time decision: it receives packets (pe_line does NRZI, unstuffing and
; SE0), checks the token address and endpoint and the CRC-16 of data, answers
; ACK, NAK, STALL or DATA0/1 a fixed time after the host's end of packet, and
; encodes its own packets (NRZI, bit stuffing, CRC-16, EOP). The host (the
; RP2350) only reads SETUP requests and stages descriptor bytes; INs are
; NAKed until it has. Host contract: sw/pemu/usbdev.py; docs/usb-device.md.
;
; 50 MHz, CLKDIV 0: one tick per clock, 33 clocks per bit (1.515 Mbit/s,
; +1.0%; low speed allows 1.5%).
; Pins: D- = pin 6 (uio[6]), D+ = pin 7 (uio[7]). LINECFG: RX_PIN = D- (high
; when idle, so the NRZI reference after SE0 is right without INV), NRZI,
; STUFF 6, ONES, SE0 (D+ is RX_PIN + 1); BITINC 1966, SAMPLE 0x80.
; IN_BASE 12 (pins bit 0 = RX_BIT, bit 1 = RX_CLK), JMP_PIN 14 (RX_EVT).
; OUT_BASE = SET_BASE = 6, OUT_COUNT = SET_COUNT = 2: value bit 0 = D-,
; bit 1 = D+, so J = 1, K = 2, SE0 = 0.
; SHIFT: IN_RIGHT, OUT_RIGHT, AUTOPULL 16, CRC_IN, CRC_OUT; CRCPOLY 0x8005.
; TIMEOUT 100: an SE0 still there 100 ticks after it was seen is a bus reset.
; The MAC unit, owned by this engine, holds the address check value and
; reads and writes the packet RAM:
;   RAM 0,1   P0, 0x800D     the token check pair for address 0
;   RAM 2,3   PN, 0x800D     the pair for the address SET_ADDRESS gives
;   RAM 4,5,6 ACK, NAK, STALL as SYNC | PID << 8
;   RAM 7     0x8623         the residue of an IN to endpoint 1
;   RAM 8,9,10 counters: good SETUPs, host ACKs, bus resets
;   RAM 16-20 the last SETUP's data (8 bytes + CRC), RAM 24-31 OUT data
; ACC = {0x800D, P}: P is the CRC preset that makes a token's 16 bits
; (address, endpoint 0, CRC-5) leave the CRC-16 residue 0x800D, so one
; compare checks address, endpoint and CRC-5 together.
; Flags: 0 SETUP pending (engine sets, host clears; INs get NAK while set),
; 1 switch to the RAM 2,3 pair at the next host ACK (host sets),
; 2 STALL the next IN (host sets, a SETUP clears), 3, 4 the last token was
; a SETUP / an OUT for us, 5 a data packet is being sent (all engine only),
; 6 the staged packet is endpoint 1's (host sets and clears).
.trap bus_reset

; ----- page 0: receive, PID dispatch, turnaround -----
init:
    set x, 0                    ; the address-0 pair
    mput mac.pa, x
    mput mac.bias, x            ; ACC = {RAM[1], RAM[0]}
    mget y, acc1                ; Y = 0x800D, the CRC-16 residue
hunt:
    mov isr, null
    wake pin                    ; an event (SE0) also ends each wait
    wait 1 pin 0                ; idle J: 1s
    wake pin
    wait 0 pin 0                ; SYNC's zeros
    jmp pin, se0
    wake pin
    wait 1 pin 0                ; SYNC's last bit
    jmp pin, se0
    set x, 3
pid4:                           ; the PID's first 4 bits
    wait any edge 1
    jmp pin, se0
    in pins, 1
    jmp x--, pid4
    mov x, ::isr                ; X = the 4 bits reversed (ISR was cleared)
    page 1
    mov pc, x                   ; the table at the start of page 1
se0:                            ; EOP, keep-alive, or a bus reset starting
    wait 1 gpio 6 timeout       ; J (D- high) again; SE0 too long: trap
    jmp hunt
bus_reset:
    wait 1 gpio 6               ; until the reset ends
    clr flag, 0
    clr flag, 1
    clr flag, 2
    clr flag, 3
    clr flag, 4
    clr flag, 5
    set x, 10
    mput mac.inc, x             ; count it for the host
    jmp init                    ; address 0 again
turn:                           ; a reply is ready: OSR (or the FIFO), Y, flag 5
    wait 1 gpio 6 timeout       ; the J that ends the host's EOP
    set x, 8
tdly:
    jmp x--, tdly [7]           ; 72 ticks: the first K comes 117 clocks
                                ; (3.5 bit times) after the J on the wires
    set x, 1
    mov isr, x                  ; line state J
    set pins, 1                 ; J on the outputs, still not driven
    set pindirs, 3              ; drive D+ and D-
    set x, 5                    ; bit stuffing: six 1s allowed after a 0
    ljmp h_cell
in_dec:
    skip !flag 0                ; IN: a SETUP the host has not handled yet
    jmp nak
    skip !flag 2
    jmp stall
    skip !flag 6                ; the staged packet is endpoint 1's
    jmp nak
    skip txdata                 ; nothing staged
    jmp nak
    set flag, 5                  ; DATA: header, bit count, payload from the FIFO
    set y, 16
    jmp turn
nak:
    set x, 5
    jmp hs
stall:
    set x, 6
    jmp hs
ack:
    set x, 4
hs:                             ; a handshake: SYNC + PID from the RAM
    mput mac.rd, x
    mget osr, rdq
    clr flag, 5
    set y, 16
    jmp turn

; ----- page 1: PID table (index = the PID's 4 bits reversed) and handlers -----
    jmp p_other                 ; 0 reserved
    jmp p_other                 ; 1 SPLIT
    jmp p_other                 ; 2 PING
    jmp p_other                 ; 3 PRE
    jmp p_ackx                  ; 4 ACK
    jmp p_other                 ; 5 NAK
    jmp p_other                 ; 6 NYET
    jmp p_other                 ; 7 STALL
    jmp p_out                   ; 8 OUT
    jmp p_in                    ; 9 IN
    jmp p_other                 ; 10 SOF
    jmp p_setup                 ; 11 SETUP
    jmp p_dat                   ; 12 DATA0
    jmp p_dat                   ; 13 DATA1
    jmp p_other                 ; 14 DATA2
    jmp p_other                 ; 15 MDATA
p_setup:
    set flag, 3
    clr flag, 4
    set x, 1                    ; RDQ = RAM 1 (0x800D): never endpoint 1
    jmp tok_rd
p_out:
    clr flag, 3
    set flag, 4
    set x, 1
    jmp tok_rd
p_in:
    clr flag, 3
    clr flag, 4
    set x, 7                    ; RDQ = RAM 7 (0x8623): an IN to endpoint 1
tok_rd:
    mput mac.rd, x
tok:
    set x, 3
tk_pid:                         ; the PID's check bits
    wait any edge 1
    jmp pin, tk_bad
    in pins, 1
    jmp x--, tk_pid
    mget x, acc0                ; P for our address
    mov crc, x
tk_bit:                         ; address, endpoint, CRC-5 into the CRC
    wait any edge 1
    jmp pin, tk_eop
    in pins, 1
    jmp tk_bit
tk_eop:
    mov x, crc
    jmp x!=y, tk_e1             ; not our address, not endpoint 0, or bad
    skip !flag 3
    jmp tk_setup
    skip !flag 4
    jmp tk_out
    ljmp in_dec                 ; an IN for us
tk_setup:
    set x, 16                   ; the SETUP's data goes to RAM 16
    jmp tk_pw
tk_out:
    set x, 24                   ; OUT data to RAM 24
tk_pw:
    mput mac.pw, x
    jmp ignore
tk_bad:
    clr flag, 3
    clr flag, 4
ignore:
    ljmp se0
p_dat:
    ljmp p_data
p_ackx:
    ljmp p_ack
p_other:
    ljmp d_drain                ; not for this device: wait for its end
tk_e1:
    ljmp tk_ep1                 ; endpoint 1, or nothing for us

; ----- page 2: DATA0/DATA1 from the host -----
p_data:
    set x, 3
dp_pid:
    wait any edge 1
    jmp pin, d_bad
    in pins, 1
    jmp x--, dp_pid
    mov crc, ~null              ; CRC-16 preset
    skip !flag 3
    jmp d_rx
    skip flag 4
    jmp d_drain                 ; no SETUP or OUT for us before it
d_rx:
    set x, 15
d_rxb:
    wait any edge 1
    jmp pin, d_eop
    in pins, 1                  ; into the CRC, and the ISR
    jmp x--, d_rxb
    mput mac.wr, isr            ; 16 bits to RAM[PW], PW + 1
    jmp d_rx
d_eop:
    mov x, crc
    jmp x!=y, d_bad             ; bad CRC-16: no answer
    skip !flag 3
    jmp d_setup
    clr flag, 4                  ; OUT data (a status stage): ACK
    ljmp ack
d_setup:
    clr flag, 3
    clr flag, 2                  ; a SETUP ends a stall
    set x, 8
    mput mac.inc, x             ; count it for the host,
    mget x, rdq                 ; (wait for the count to land)
    set flag, 0                 ; then: SETUP pending, NAK INs until the host is ready
    ljmp ack
p_ack:                          ; the host took our DATA
    wait any edge 1
    jmp pin, a_eop
    jmp p_ack
a_eop:
    set x, 9
    mput mac.inc, x             ; count it for the host
    skip flag 1
    jmp d_bad
    clr flag, 1                  ; the status stage of SET_ADDRESS is done:
    set x, 2                    ; answer at the new address from now on
    mput mac.pa, x
    mput mac.bias, x            ; ACC = {RAM[3], RAM[2]}
    mget y, acc1
    jmp d_bad

d_drain:
    wait any edge 1
    jmp pin, d_bad
    jmp d_drain
d_bad:
    clr flag, 3
    clr flag, 4
    ljmp se0

; ----- pages 3-5: transmit. Every line state lasts 33 ticks. -----
; One loop per phase: header (SYNC + PID), data, CRC-16. Each starts at a
; page start, where `out pc, 1` lands: word 0 for a 0 bit, word 1 for a 1.
; X counts the 1s left before a stuffed 0; Y counts the bits left in the
; phase; ISR holds the line state (J = 1, K = ~1), so `mov isr, ~isr` is
; the NRZI transition. The ticks are numbered from `mov pins` (t0).
; 12 unused words, so the next part starts at word 192 (page 3)
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
    jmp h_zero                  ; t15: a 0 bit
    jmp x--, h_one              ; t15: a 1 bit
    jmp h_six                   ; t16: the sixth 1: a stuffed 0 follows it
h_cell:
    mov pins, isr               ; t0: this bit's line state
    jmp y--, h_pad              ; t1
    skip flag 5                 ; t2: header done. A data packet?
    jmp h_eop                   ; t3: a handshake: EOP next
    pull                        ; t4: the bit count
    mov y, osr                  ; t5
    out null, 16                ; t6: OSR empty: the payload autopulls
    mov crc, ~null              ; t7: CRC-16 preset
    jmp !y, h_zlp               ; t8
    jmp y--, h_go [2]           ; t9-11 (the data loop's first fetch has no check)
h_go:
    ljmp d_fetch                ; t12-13 -> t14
h_zlp:                          ; no payload: the CRC (0x0000) next
    mov osr, ~crc               ; t9
    mov osr, ::osr              ; t10: sent MSB first
    set y, 15                   ; t11
    ljmp c_fetch                ; t12-13 -> t14
h_eop:
    ljmp eop [27]               ; t4, t5-32 -> t33
h_pad:
    nop [11]                    ; t2-13
h_fetch:
    out pc, 1                   ; t14: next bit (into the CRC)
h_zero:
    mov isr, ~isr               ; t16: transition
    set x, 5 [14]               ; t17-31
    jmp h_cell                  ; t32
h_one:
    jmp h_cell [16]             ; t16-32
h_six:
    jmp h_stuff [15]            ; t17-32
h_stuff:
    mov pins, isr               ; t0: the sixth 1
    mov isr, ~isr               ; t1: then a stuffed 0
    set x, 5 [29]               ; t2-31
    jmp h_cell                  ; t32

; 31 unused words, so the next part starts at word 256 (page 4)
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
    jmp d_zero
    jmp x--, d_one
    jmp d_six
d_cell:
    mov pins, isr               ; t0
    jmp y--, d_pad              ; t1
    mov osr, ~crc               ; t2: payload done: the CRC-16 next,
    mov osr, ::osr              ; t3: inverted, MSB first
    set y, 15 [7]               ; t4-11
    ljmp c_fetch                ; t12-13 -> t14
d_pad:
    nop [11]                    ; t2-13
d_fetch:
    out pc, 1                   ; t14
d_zero:
    mov isr, ~isr               ; t16
    set x, 5 [14]               ; t17-31
    jmp d_cell                  ; t32
d_one:
    jmp d_cell [16]
d_six:
    jmp d_stuff [15]
d_stuff:
    mov pins, isr
    mov isr, ~isr
    set x, 5 [29]
    jmp d_cell

; 43 unused words, so the next part starts at word 320 (page 5)
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
.word 0
    jmp c_zero
    jmp x--, c_one
    jmp c_six
c_cell:
    mov pins, isr               ; t0
    jmp y--, c_pad              ; t1
    jmp eop [30]                ; t2-32: CRC done
c_pad:
    nop [11]
c_fetch:
    out pc, 1                   ; t14
c_zero:
    mov isr, ~isr
    set x, 5 [14]
    jmp c_cell
c_one:
    jmp c_cell [16]
c_six:
    jmp c_stuff [15]
c_stuff:
    mov pins, isr
    mov isr, ~isr
    set x, 5 [29]
    jmp c_cell
eop:                            ; t33
    set pins, 0 [31]            ; SE0 ...
    nop [31]
    nop [1]                     ; ... 66 ticks
    set pins, 1 [31]            ; J, 33 ticks
    nop
    set pindirs, 0              ; release the bus
    mget y, acc1                ; the residue again
    ljmp hunt

; ----- page 5, after the EOP: an IN to endpoint 1 -----
tk_ep1:                         ; X = the token's residue, not endpoint 0's
    mget y, rdq                 ; 0x8623 for an IN, 0x800D for a SETUP or OUT
    jmp x!=y, e1_no             ; not an IN to endpoint 1 at our address
    skip !flag 0                ; a SETUP the host has not handled yet
    jmp e1_nak
    skip flag 6                 ; nothing staged for endpoint 1
    jmp e1_nak
    skip txdata
    jmp e1_nak
    set flag, 5                 ; DATA: header, bit count, payload from the FIFO
    set y, 16
    ljmp turn
e1_nak:
    ljmp nak
e1_no:
    mget y, acc1                ; the residue again
    ljmp tk_bad
