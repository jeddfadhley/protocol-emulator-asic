.program caliper_tx
; Digital caliper (cheap generic "Chinese scale") transmitter.
; A packet is 24 bits, LSB first, each sampled on a rising CLK edge:
; 16 bits of value (word 1), then 8 flag bits (low byte of word 2;
; flag bit 4 = negative, bit 7 = inch).
; Config: side_base = CLK, out_base = DATA, out_count = 1, out_right.
; One bit = 6 ticks: DATA changes with CLK low (3 ticks), CLK high 3 ticks.
.side_set 1
.wrap_target
    pull            side 0      ; value word (CLK idles low while waiting)
    set x, 15       side 0
num:
    out pins, 1     side 0 [2]  ; DATA set up while CLK is low
    jmp x--, num    side 1 [2]  ; CLK rises: the receiver samples DATA
    pull            side 0      ; flag word
    set x, 7        side 0
flg:
    out pins, 1     side 0 [2]
    jmp x--, flg    side 1 [2]
.wrap
