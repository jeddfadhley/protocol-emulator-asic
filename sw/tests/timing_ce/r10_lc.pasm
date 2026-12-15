.program r10_lc
; Judge 3, round 10 (CE-L): OUT drives pin 0 with TX data; the wait reads pin 12, which
; with LINECFG.EN (RX_PIN = 0) is the line decoder's RX_BIT, i.e. pin 0 read back. The
; pin map alone shows no overlap. Flagged since round 10: the tool and the independent
; check model LINECFG (line_en, rx_pin; unknown counts as on, any pin).
; timing-config: in_base=0,out_base=0,out_count=1,jmp_pin=8,diff=0
    pull
    out pins, 1
    wait 1 gpio 12
    set pins, 1
h:  jmp h
