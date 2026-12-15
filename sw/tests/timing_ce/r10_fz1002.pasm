.program r10_fz1002
.side_set 3 pindirs
; Judge 3, round 10 (fz_1002, class A from the free-form fuzz): a data `skip pin`
; cancels `mov pindirs, x` (X host-set), then `wait any edge 0` reads a pin that
; write drives. Flagged since round 10.
; timing-config: autopull,pull_thresh=8,autopush,push_thresh=2,crc_out,x=1,y=1,crc=32768
.wrap_target
L0: push noblock side 7
L1: mov crc, crc swap side 4 [2]
L2: page 1 side 1
L3: clr flag, 0 side 6
L4: wait 0 flag 0 side 1
L5: skip pin side 3
L6: mov pindirs, x side 5
L7: wait any edge 0 timeout side 7
L8: nop side 5
L9: nop side 6
L10: wait 1 flag 1 side 2
L11: set pins, 1 side 1
L12: set pins, 0 side 6 [3]
.wrap
