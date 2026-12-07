.program sda2506_ctrl
; SDA 2506-5 controller (command side), as sigrok's sda2506 decoder reads it.
;
; Pins: side-set bit 0 = CLK, side-set bit 1 = CE, out pin = DATA.
; Shift right (LSB first). Per command the host pushes two words:
;   word 1: the 16 command bits in wire order, bit 0 first:
;           [7:0] data, [14:8] address, [15] CB (1 = write/erase, 0 = read)
;   word 2: bit 0 = DATA level while CE falls (0 = write, 1 = erase)
; Sequence: CE high (idle); 16 bits, DATA changes while CLK is low and is
; taken on the CLK rising edge; then DATA = mode, CE falls (the command
; executes), CE rises again (ends a write/erase), back to idle.
; One bit = 8 ticks (4 low, 4 high).
.side_set 2
.wrap_target
    pull            side 2          ; idle: CE high, CLK low
    set x, 15       side 2
bit:
    out pins, 1     side 2 [3]      ; CLK low: DATA changes
    jmp x--, bit    side 3 [3]      ; CLK rises: the device takes DATA
    pull            side 2 [3]      ; CLK low; the mode word
    out pins, 1     side 2 [3]      ; DATA = 0 (write) / 1 (erase)
    nop             side 0 [7]      ; CE falls: the command executes
    nop             side 0 [7]
    nop             side 2 [3]      ; CE rises: end of the command
.wrap
