.program swd_stream
.side_set 1
.wrap_target
    out pindirs, 1      side 0      ; this bit: 1 = host drives, 0 = target drives
    out pins, 1         side 0      ; the host's bit (ignored when released)
    in pins, 1          side 1 [1]  ; rising edge: sample (autopush at 8)
.wrap
