.program ac97
.define SYNC 8
.define BIT_CLK 9

; SYNC announces the tag one bit early. Even if it first appears
; on the fall, the next rise is at least two ticks after SYNC.
    wait 1 gpio SYNC
    wait 0 gpio BIT_CLK

; Start at tag bit 15. Autopush gives a tag word, then 15 words of
; packed slots, then the next complete tag, with no gap between frames.
.wrap_target
    wait 1 gpio BIT_CLK
    wait 0 gpio BIT_CLK
    in pins, 1              ; RX_BIT holds SDATA_OUT from the tick of the fall
.wrap
