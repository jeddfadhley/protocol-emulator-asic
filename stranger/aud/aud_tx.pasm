; AUD branch-trace transmitter (Renesas AUD, as sigrok's "aud" decoder reads it)
;
; Pins: side-set (1)       -> AUDCK   (decoder samples on its rising edge)
;       SET_BASE, 5 bits   -> bit0 nAUDSYNC, bits1-4 AUDATA0..3
;       OUT_BASE, 4 bits   -> AUDATA0..3 (OUT_RIGHT: nibbles leave LSB first)
; Host feeds, per message: one header word = command nibble (8, 9, A or B),
; then the address bits (one 16-bit word, two for command B).
; The firmware works out the nibble count (1 << (cmd & 3)), drives SYNC,
; the clock and every nibble, then one idle cycle (SYNC=1, data=3) that
; closes the message so the decoder annotates it.
.program aud_tx
.side_set 1
.wrap_target
    pull              side 1    ; header (clock idles high while waiting)
    mov x, osr        side 0    ; falling edge; keep a copy of the header
    set pins, 1       side 0    ; SYNC=1
    out pins, 4       side 0    ; data = command nibble
    mov osr, x        side 1    ; rising edge: command sampled with SYNC=1
    out x, 2          side 1    ; x = cmd & 3
    set y, 1          side 1
dbl:
    jmp !x, go        side 1    ; y = 1 << x
    mov y, y + y      side 1
    jmp x--, dbl      side 1
go:
    pull              side 1    ; first address word (autopull fetches the 2nd)
    jmp y--, nib      side 1    ; y = nibble count - 1
nib:
    set pins, 0       side 0    ; falling edge, SYNC=0
    out pins, 4       side 0    ; next address nibble, least significant first
    jmp y--, nib      side 1    ; rising edge: nibble sampled
    set pins, 7       side 0    ; idle cycle: SYNC=1, data=0x3
    nop               side 1    ; rising edge: decoder emits the address
.wrap
