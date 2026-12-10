.program mdio
; IEEE 802.3 clause 22 MDIO station manager: reads and writes Ethernet PHY
; registers. Written after the hardware was frozen.
;
; The firmware sends whole frames: 32 preamble ones, then the host's header
; (start 01, opcode, PHY address, register address), then for a write the
; turnaround 10 and 16 data bits, all MSB first; for a read it releases MDIO
; for the turnaround and samples the PHY's 0 and 16 data bits.
; MDIO is driven while MDC is low and sampled by the PHY on the rising edge.
; The PHY drives read data 0-300 ns after a rising edge; the firmware samples
; it at the next rising edge, 400 ns later (like swd.pasm).
; Each bit is 4 ticks (2 low, 2 high). CLKDIV = 4: MDC = 2.5 MHz at 50 MHz,
; the clause 22 maximum (high and low 200 ns, minimum 160 ns); a frame takes
; 25.6 us. The read sample comes 400 ns after the PHY's rising edge, minus
; about 60 ns for the input synchronizer: enough for the 300 ns maximum.
; If the host is slow with the data word of a write, MDC stops low (MDC has
; no minimum frequency).
; Pins: MDC = side_base; MDIO = out_base = set_base = in_base (a uio pin
; with the usual 1.5 kOhm pull-up). Config: set_count = 1, autopull at 16,
; shift left (MSB first), Y = 0x6000 (kept: the read/write threshold).
;
; TX: a header word 01 op[1:0] phy[4:0] reg[4:0] ta[1:0] (MSB first, as on
; the wire; ta = 10 for a write); a write adds the data word. Header words
; of 0x6000 or more (opcode 1x) are reads.
; RX, for each read: the second turnaround bit (0 = a PHY answered,
; 1 = nobody did), then the 16 data bits (0xFFFF from an empty address).
.side_set 1
; Every bit is 4 ticks (MDC low on ticks 0-1, high on 2-3), and the gaps
; between frames are whole bits with MDC low, so frames sent back to back
; stay on one 4-tick grid: 2 idle bits after a frame (and before the first).
.wrap_target
frame:
    pull                side 0          ; the header
    set pins, 1         side 0
    set pindirs, 1      side 0          ; drive MDIO
    set x, 30           side 0          ; one idle bit
preamble:
    nop                 side 0 [1]
    jmp x--, preamble   side 1 [1]      ; 31 ones
    mov x, osr          side 0          ; the 32nd one
    skip x<y            side 0          ; header >= 0x6000: a read
    jmp read            side 1
    set x, 31           side 1          ; write: 14 header + 2 turnaround + 16 data
write_bit:
    out pins, 1         side 0 [1]
    jmp x--, write_bit  side 1 [1]      ; the PHY samples on the rising edge
    set pindirs, 0      side 0 [3]      ; release MDIO: idle
    jmp frame           side 0 [3]
read:
    set x, 13           side 1
header_bit:
    out pins, 1         side 0 [1]
    jmp x--, header_bit side 1 [1]
    set pindirs, 0      side 0 [1]      ; turnaround: release MDIO
    set x, 15           side 1 [1]      ; first turnaround bit (Z)
    nop                 side 0 [1]
    in pins, 1          side 1 [1]      ; second turnaround bit: the PHY's 0
    push                side 0 [1]
read_bit:
    in pins, 1          side 1 [1]      ; sample the bit the PHY set a period ago
    jmp x--, read_bit   side 0 [1]
    push                side 0 [1]
.wrap
