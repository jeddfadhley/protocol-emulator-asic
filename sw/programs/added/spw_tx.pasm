.program spw_tx
; SpaceWire transmitter (Data-Strobe encoding, ECSS-E-ST-50-12C 6.3.1), not
; shipped. The host does all the encoding: it builds the characters (parity,
; data-control flag, data LSB first, NULL = ESC + FCT; clauses 7.2-7.4), turns
; the bit stream into the two wire levels per bit (D = the bit, S toggles when
; D does not change), and packs 8 bits a word, bit k as word bits 2k (D) and
; 2k+1 (S). The engine shifts the level pairs out, one per tick, so a bit is
; CLKDIV + 1 clocks: 10 Mb/s at CLKDIV 4, 50 Mb/s at CLKDIV 0 (50 MHz).
; A word whose tail repeats the last levels sends nothing in that tail (no
; transition is no bit), so a stream need not fill whole words.
; If the TX FIFO runs dry the wires hold their levels (a far end would see a
; disconnect after 850 ns): feed it from the packet RAM with a TX DMA.
; Config: out_base = D pin, S = D + 1, out_count 2, out_right, autopull,
; pull_thresh 16.
.wrap_target
    out pins, 2
.wrap
