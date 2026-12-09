.program i2s_tx
; I2S transmitter (controller): 16-bit words, MSB first, Philips timing.
; SD changes while SCK is low; the receiver samples on SCK rising edges.
; WS changes one SCK period before the MSB of each word (together with the
; LSB of the word before), WS = 0 left, 1 right.
;
; Pins: side-set bit 0 = SCK (SIDE_BASE), side-set bit 1 = WS (SIDE_BASE+1),
;       OUT_BASE = SD (out_count 1). MSB-first OSR (OUT_RIGHT = 0).
; Host: WS idles high, SCK low. Feed 16-bit words left, right, left, right...
; One bit = 2 ticks (1 low, 1 high); the first bit of a word has 2 low ticks
; (the pull). While the TX FIFO is empty the engine waits at a pull with
; SCK low and WS steady, so a stalled stream shows no clock edge.
.side_set 2
    set x, 14       side 0b00   ; lead-in: WS falls one bit before the first left MSB
    nop             side 0b01   ;   lead-in clock (the "LSB" of no word)
.wrap_target
left:
    pull            side 0b00   ; SCK low, WS = left
lbit:
    out pins, 1     side 0b00   ; bits 15..1: SD changes, SCK low
    jmp x--, lbit   side 0b01   ; SCK high (sample)
    out pins, 1     side 0b10   ; LSB, WS -> right
    set x, 14       side 0b11
right:
    pull            side 0b10
rbit:
    out pins, 1     side 0b10
    jmp x--, rbit   side 0b11
    out pins, 1     side 0b00   ; LSB, WS -> left
    set x, 14       side 0b01
.wrap
