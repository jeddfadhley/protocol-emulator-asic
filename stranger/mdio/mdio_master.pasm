.program mdio_master
; MDIO / SMI management-frame controller (IEEE 802.3 clause 22 and 45).
; Pins: MDC = side_base (driven: the host sets PIN_OE for it), MDIO =
; out_base = set_base = in_base. MDIO is open drain: PIN_OUT stays 0 and
; the program drives its direction (pindir 1 pulls the line low, 0
; releases it to the pull-up, which reads 1).
; Config: set_count = 1, out_count = 1, shift left (MSB first), autopush at
; 16, no autopull.
;
; Each frame is two TX words, sent MSB first after a 32-bit preamble of 1s:
;   word 1: ST(2) OP(2) PHYAD/PRTAD(5) REGAD/DEVAD(5) TA(2)
;   word 2: DATA(16)
; For a read the host sends TA and DATA as 1s, so the line is released and
; the PHY drives the second TA bit and the data.
; Every one of the 32 frame bits is sampled at the MDC rising edge and
; pushed: two RX words per frame (word 2 is the data the PHY returned).
; One bit = 6 ticks: MDC low 3 ticks (MDIO changes at its start), high 3.
.side_set 1
.wrap_target
    pull                 side 0      ; word 1 of the next frame; MDC idles low
    set pindirs, 0       side 0      ; release MDIO: preamble 1s
    set x, 31            side 0
pre:
    nop                  side 0 [2]
    jmp x--, pre         side 1 [2]  ; 32 preamble clocks
    set y, 1             side 0      ; two 16-bit words
word:
    mov osr, ~osr        side 0      ; 1 -> release, 0 -> pull low
    set x, 15            side 0
bit:
    out pindirs, 1       side 0 [2]  ; MDIO changes while MDC is low
    in pins, 1           side 1 [1]  ; MDC rises; sample MDIO (autopush)
    jmp x--, bit         side 1
    jmp y--, word2       side 0
    set pindirs, 0       side 0      ; end of frame: release MDIO
.wrap
word2:
    pull                 side 0      ; the frame's data word
    jmp word             side 0
