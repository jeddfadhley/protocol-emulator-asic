.program tdm_data
; Engine 0. IN_BASE = 12, the previous tick's serial data.
    wait 1 flag 0         ; three ticks after the sync capture edge
.wrap_target
    wait 1 gpio 8         ; first high sample of the next BCLK
    in pins, 1            ; shift that sample's data, autopush every 16
    wait 0 gpio 8         ; wait for low before looking for another high
.wrap
