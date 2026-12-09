.program gpib_talker
; IEEE-488 (GPIB) controller-in-charge / talker: sends one byte per TX FIFO
; word over the 8-bit parallel bus with the three-wire handshake
; (DAV out, NRFD and NDAC in). All bus lines are active low (1 = high level
; = false); the program inverts the word, so the host writes positive logic.
;
; TX word: [7:0] the byte, [8] EOI (assert with this byte), [9] ATN
; (this byte is a command/address byte).
;
; Pins (OUT_BASE = 8, OUT_COUNT = 11, pin k of the write = word bit k):
;   8-14  DIO1-DIO7      (uo_out[0:6])
;   15    (no output; bit 7 of the write is a dummy)
;   0     DIO8           (uio 0)
;   1     EOI            (uio 1, also SET_BASE, SET_COUNT = 1)
;   2     ATN            (uio 2)
;   3     DAV            (uio 3, side-set)
;   input 8 = ui_in[0]   NRFD from the listener(s)
;   input 9 = ui_in[1]   NDAC from the listener(s)
; Config: out_right, in_right (bits enter the ISR at the top).
; CLKDIV 24: one tick = 0.5 us at 50 MHz.
.side_set 1
.wrap_target
    pull block          side 1      ; DAV false (high) between bytes
    ; Build the pin image in the ISR: [6:0] = DIO1-7, [7] = 0 (pin 15),
    ; [8] = DIO8, [9] = EOI, [10] = ATN. With IN_RIGHT the first bits in end
    ; at the bottom once 16 bits have gone in.
    in osr, 7           side 1      ; byte bits 0-6
    out null, 7         side 1      ; drop them from the OSR (LSB first)
    in null, 1          side 1      ; the dummy pin-15 bit
    in osr, 3           side 1      ; byte bit 7, EOI, ATN
    in null, 5          side 1      ; fill to 16 bits
    mov pins, ~isr      side 1 [3]  ; drive DIO, EOI, ATN (active low); T1 settle 2 us
    wait 1 gpio 8       side 1      ; NRFD false: every listener is ready for data
    wait 1 gpio 9       side 0      ; DAV true; wait for NDAC false: data accepted
    nop                 side 1      ; DAV false
    set pins, 1         side 1      ; EOI false (after DAV, so EOI covers the byte)
.wrap
