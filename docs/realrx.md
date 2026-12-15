# Real-world receive test

Real logic-analyser captures, harvested from other people's projects for the
neural-net study (`sw/pemu/nn/R6_DATA.md`, `R7_DATA.md`), are replayed into
the chip's cycle-exact model running its existing receiver programs. The
bytes the chip receives are compared with sigrok's decode of the same edges.
No firmware was written for this test, and the receiver programs are not
changed: only their registers (CLKDIV, pins, X, TIMEOUT) are set.

Code: `sw/pemu/realrx.py`. Tests: `sw/tests/test_realrx.py` (synthetic
captures, no downloaded file). RTL run: `test/test_realrx_rtl.py`.

## Result

On 2026-12-09, 142 wires were run on the model (`python3 -s -E -m pemu.realrx
run`; the results file `build/realrx/results.json` is not committed because it
holds short decoded excerpts). Two numbers, reported separately:

- **100/142 at the nominal-baud divider.** CLKDIV is set from the stated
  baud rate (analyzer or README). 40 wires do not match, and 2 have no valid
  frame in the window on either side.
- **124/140 with the divider set from the measured baud (as autodetect
  does).** The 140 are the wires with traffic. The 24 extra matches are
  UART wires where the stated-baud divider made the chip slower than the
  sender (see below).

Of the 6,613 bytes sigrok decodes in the windows, the chip receives 5,241 in
the same order at the nominal divider (difflib sequence match). All 28 SPI
wires (mode 0) and all 5 WS2812 wires match.

The 16 wires that fail under both rules:

- 11 UART wires at 921,600, 1,843,200 or 1,875,000 baud. No 50 MHz divider
  is within ±3 % of these rates (uart_rx samples 8 times per bit).
- 5 PS/2 wires with host-to-device traffic the harness does not remove.

Each is listed below with its reason.

## Method

1. **Wires.** The round-6 and round-7 catalogues (`r6data.catalogue`,
   `r7data.catalogue`). The round-7 copyleft group (8 sources: usbpd-lukasz,
   mvb, ds18b20, vidgrok, ccd-jeep, tuya, jeti, crsf) is dropped as one
   block. The FRESH-TEST, FRESH-IR and FRESH4 sets are not opened. Capture
   files are never committed: fetch them by hash with `python3 -s -E -m
   pemu.nn.r6data fetch` and `... r7data fetch`.
2. **Configuration.** Settings come from the capture's own Saleae analyzer
   (baud rate, bits, parity, bit order, inversion, SPI mode and word size)
   where one exists. Otherwise they come from the README (brlumen 921,600;
   adamshal 115,200; alientek uart_tx_115200; dutchmate phase1 460,800).
   Otherwise they are measured from the edges and marked "measured". The
   baud rate is always measured as well. Where the analyzer disagrees with
   the signal by more than 5 % and the measured rate explains the edges
   clearly better, the measured rate is used and the wire is marked. This
   happened on two scottapotamas files whose analyzers say 57,600 while the
   line runs at 115,200.
3. **Window.** Each wire is cut to one window that both decoders see. The
   window starts at a clean idle point: UART idle for 11 bit times, SPI chip
   select falling or a clock gap, PS/2 clock idle for 300 us, or WS2812 low
   for 50 us. It holds at most 64 UART or SPI bytes, 48 PS/2 frames or 96
   WS2812 bytes, and at most 2.5 M model clocks. Idle gaps longer than a
   protocol-safe length are shortened to that length: 12 bit times for UART,
   4 clock periods (at least 2 us) for SPI, 3 ms for PS/2 and 300 us for
   WS2812. The receivers wait for an edge, so a shorter idle changes nothing
   they decode.
4. **Chip.** The window's edges drive ui_in pins of the model
   (`sw/pemu/model.py`). The model runs at 50 MHz, and each edge lands on
   the nearest clock. The program is uart_rx, spi_device (MISO on an unused
   pin; CS_N held low where no chip select was recorded), ps2_host
   (CLKDIV 49; TIMEOUT 2 ms instead of 15 ms, because it only receives) or
   pulse_bits (set up as `autodetect.live_decode` does). An RX DMA moves
   every received word into the packet RAM, and the host reads it back
   afterwards.
5. **sigrok.** The decoders are libsigrokdecode's own (uart, spi, ps2,
   rgb_led_ws281x), unmodified, at the commit pinned in `sw/pemu/sigrok.py`
   (71f4514). They are run by that module's stand-in for libsigrokdecode,
   because sigrok-cli does not build on the Mac used here. They see the
   capture's own sample rate. Timing exports on a 1 ns grid (CSV) and
   captures above 100 MHz are re-gridded to 10 ns. The real sigrok-cli
   checks the stand-in on GitHub: see "Checked with the real sigrok-cli".
6. **Pass rule** (declared before the run): the chip's bytes equal sigrok's
   valid bytes exactly. A UART frame that sigrok flags with a framing error
   is left out of the reference, because uart_rx drops such frames by design.

PS/2: ps2_host is the host's own receiver. On its own port no other host
pulls CLK low. The captures are taps between a real PC and a keyboard or
mouse, so the harness cuts the host's traffic from the window for both
decoders. It cuts host-to-device frames (CLK held low, DATA low at release,
then 11 device clocks) and the host's inhibit pulses (CLK held low for
longer than 1.4 times the device's own clock low; this PC holds it for about
65 us after each byte). Without the cut, 1 of the 14 PS/2 wires matched.
The window line `host_frames_cut` / `inhibits_cut` of each result counts
what was cut.

## By source

| protocol | source | wires run | matched | mismatched | no valid frame | bytes (sigrok) | bytes matched | mismatched wires that match at the measured baud's CLKDIV | config from |
|---|---|---|---|---|---|---|---|---|---|
| ps2 | kamocat | 2 | 1 | 1 | 0 | 28 | 15 |  | names |
| ps2 | usb4vc | 12 | 7 | 4 | 1 | 216 | 186 |  | analyzer |
| spi | emotion | 8 | 8 | 0 | 0 | 512 | 512 |  | measured (mode); names |
| spi | flipper-spi | 1 | 1 | 0 | 0 | 63 | 63 |  | analyzer |
| spi | fw-reference | 4 | 4 | 0 | 0 | 254 | 254 |  | analyzer |
| spi | gigahawk | 1 | 1 | 0 | 0 | 64 | 64 |  | measured (mode); names |
| spi | therealdreg | 3 | 3 | 0 | 0 | 192 | 192 |  | analyzer |
| spi | usb4vc | 11 | 11 | 0 | 0 | 703 | 703 |  | analyzer |
| uart | adamshal | 2 | 2 | 0 | 0 | 99 | 99 | 0 | PHYSICAL-SETUP.md: 115200 |
| uart | alientek | 4 | 4 | 0 | 0 | 100 | 100 | 0 | file name: uart_tx_115200; measured |
| uart | bm13xx | 1 | 1 | 0 | 0 | 7 | 7 | 0 | analyzer |
| uart | brlumen | 4 | 0 | 4 | 0 | 49 | 12 | 0 | README: 921600 8n1 |
| uart | dutchmate | 14 | 0 | 14 | 0 | 562 | 87 | 14 | file name: 460800; measured |
| uart | f-steff | 3 | 0 | 3 | 0 | 176 | 26 | 1 | analyzer |
| uart | fw-reference | 2 | 2 | 0 | 0 | 72 | 72 | 0 | analyzer |
| uart | gustavomurta | 3 | 0 | 3 | 0 | 189 | 146 | 3 | analyzer |
| uart | hla-stream | 1 | 1 | 0 | 0 | 64 | 64 | 0 | analyzer |
| uart | levoit | 15 | 15 | 0 | 0 | 233 | 233 | 0 | analyzer |
| uart | mdfu | 4 | 3 | 0 | 1 | 47 | 47 | 0 | analyzer |
| uart | rc-light | 1 | 1 | 0 | 0 | 64 | 64 | 0 | analyzer |
| uart | rusty-meter | 1 | 1 | 0 | 0 | 16 | 16 | 0 | measured |
| uart | scottapotamas | 35 | 24 | 11 | 0 | 2212 | 1588 | 6 | analyzer |
| uart | serialtap | 2 | 2 | 0 | 0 | 74 | 74 | 0 | measured |
| uart | therealdreg | 1 | 1 | 0 | 0 | 62 | 62 | 0 | analyzer |
| uart | usb4vc | 1 | 1 | 0 | 0 | 64 | 64 | 0 | analyzer |
| uart | wuxx-dslogic | 1 | 1 | 0 | 0 | 11 | 11 | 0 | measured |
| ws2812 | alientek | 1 | 1 | 0 | 0 | 96 | 96 |  | measured |
| ws2812 | govee | 1 | 1 | 0 | 0 | 96 | 96 |  | measured |
| ws2812 | hutscape | 3 | 3 | 0 | 0 | 288 | 288 |  | measured |
| **total** | | **142** | **100** | **40** | **2** | **6613** | **5241** | **24** | |

The UART column "mismatched wires that match at the measured baud's CLKDIV"
counts wires that match on a second run with the CLKDIV nearest the baud
measured in the window, or the next faster one. sigrok's side does not
change on that run.

## Not run

| protocol | not run: reason | wires |
|---|---|---|
| biss | BiSS: no BiSS receiver program | 3 |
| bus | no traffic on the labelled channel | 10 |
| i2c | I2C: no I2C receiver program | 21 |
| icsp | PIC ICSP: no receiver program | 2 |
| spi | 9-bit words | 1 |
| spi | LSB first | 6 |
| spi | SCK x MHz > clk / 16 | 2 |
| spi | SPI mode 2 | 4 |
| spi | SPI mode 3 | 6 |
| uart | 7-bit frames | 2 |
| uart | 9-bit frames | 95 |
| uart | CAN bus | 1 |
| uart | IO-Link COM frames are 8E1 | 1 |
| uart | MSB first | 2 |
| uart | baud not measurable | 1 |
| uart | inverted line | 8 |
| uart | no traffic on the labelled channel | 26 |

Notes: "9-bit frames" is wheelwriter (94 wires, 9 data bits per its README)
plus one levoit wire where measurement shows a 10th bit. "No traffic"
wires carry a label from an analyzer whose channel has no edges in that
file (stale analyzer settings). These are below the catalogue's 16-run
threshold and are not in the official counts. In-scope wires outside the
no-firmware set would need small receiver variants: 9-bit, parity and
inverted UART, other SPI modes, LSB-first SPI and an I2C sniffer.

## Why the failures fail

- **UART slower than the sender (24 wires; all match at a faster
  CLKDIV).** uart_rx waits for the next start bit 3 ticks after the
  centre of the stop bit. If the chip's bit time is longer than the
  sender's and the next frame follows with little idle, the chip misses
  that start bit and decodes from a later falling edge. At 460,800 baud the
  nearest 50 MHz divider (CLKDIV 13, 446,429 baud) is 3.1 % slow. CLKDIV
  12 (480,769, +4.3 %) receives all 20 such wires correctly. Four senders
  stated as 115,200 actually run at 117,560 to 117,890 baud. CLKDIV 52
  (the measured baud) receives them.
- **UART at 921,600 baud and above (11 wires).** The dividers next to
  921,600 are CLKDIV 6 (-3.1 %) and CLKDIV 5 (+13.0 %). The second is too
  fast to sample 8 bits, so neither works. At 1,843,200 and 1,875,000 baud,
  CLKDIV 2 is 11 to 13 % fast. brlumen's captures also sample at 4 MHz,
  which is 4.3 samples per bit.
- **PS/2 host traffic (5 wires).** In these captures sigrok itself flags
  parity errors (2 to 3 per wire, except ps2mouse_bootup), and the chip
  pushes frames whose start, stop or parity bits are wrong. The host frames
  and inhibits that the harness did not recognise are counted in each wire's
  window info. The two receivers resynchronise differently: sigrok skips a
  clock with DATA high, while ps2_host waits for its 2 ms timeout.
  glitch2 still matches 19 of 22 bytes.
- **No valid frame (2 wires).** One MDFU window holds a single frame with a
  framing error. In one USB4VC capture the window holds only host
  traffic (19 host-to-device frames cut), so neither side decodes a byte.

Per wire (every wire that did not match; the reason is derived from the
numbers in the row by `realrx.reason`):

| wire | capture rate | stated | chip | sigrok frames (errors) | sigrok / chip / matched bytes | reason |
|---|---|---|---|---|---|---|
| r6:brlumen:rt-ti-lmx9838-lmx9838-gap-read-local-bda:0 | 4 MHz | 921,600 baud | CLKDIV 6 | 8 (0) | 8 / 4 / 2 | capture at 4 MHz is 4.3 samples per bit; baud rounding at 50 MHz: the nearest CLKDIV (6) gives 892,857 baud (-3.1 %); no CLKDIV near the measured baud matches either (CLKDIV 5: +13.0 %) |
| r6:brlumen:rt-ti-lmx9838-lmx9838-gap-read-local-bda:1 | 4 MHz | 921,600 baud | CLKDIV 6 | 7 (0) | 7 / 3 / 2 | capture at 4 MHz is 4.3 samples per bit; baud rounding at 50 MHz: the nearest CLKDIV (6) gives 892,857 baud (-3.1 %); no CLKDIV near the measured baud matches either (CLKDIV 5: +13.0 %) |
| r6:brlumen:t-ti-lmx9838-lmx9838-gap-read-local-name:0 | 4 MHz | 921,600 baud | CLKDIV 6 | 27 (0) | 27 / 12 / 6 | capture at 4 MHz is 4.3 samples per bit; baud rounding at 50 MHz: the nearest CLKDIV (6) gives 892,857 baud (-3.1 %); no CLKDIV near the measured baud matches either (CLKDIV 5: +13.0 %) |
| r6:brlumen:t-ti-lmx9838-lmx9838-gap-read-local-name:1 | 4 MHz | 921,600 baud | CLKDIV 6 | 7 (0) | 7 / 3 / 2 | capture at 4 MHz is 4.3 samples per bit; baud rounding at 50 MHz: the nearest CLKDIV (6) gives 892,857 baud (-3.1 %); no CLKDIV near the measured baud matches either (CLKDIV 5: +13.0 %) |
| r6:kamocat:-mouse-ps2-qnx-mouse-initialize-and-move:1-4 | 0.5 MHz | PS/2 | CLKDIV 49 | 15 (3) | 15 / 13 / 2 | host-side traffic: the harness cut 7 host-to-device frames and 14 inhibits, but sigrok still flags 3 parity errors and the chip 11 bad frames: frames the cut did not recognise as the host's |
| r6:Scottapotamas:firmware-hc-05-460800-1024B:5 | 40 MHz | 460,800 baud | CLKDIV 13 | 64 (0) | 64 / 29 / 10 | baud rounding at 50 MHz: the nearest CLKDIV (13) gives 446,429 baud (-3.1 %); uart_rx waits for the next start bit only 3 ticks after the stop bit's centre, so a chip slower than the sender misses a start bit that follows with little idle; matches at CLKDIV 12 (+4.3 % from the stated baud) |
| r6:Scottapotamas:firmware-hc-05-460800-1024B:6 | 40 MHz | 460,800 baud | CLKDIV 13 | 64 (1) | 63 / 30 / 12 | baud rounding at 50 MHz: the nearest CLKDIV (13) gives 446,429 baud (-3.1 %); uart_rx waits for the next start bit only 3 ticks after the stop bit's centre, so a chip slower than the sender misses a start bit that follows with little idle; matches at CLKDIV 12 (+4.3 % from the stated baud) |
| r6:Scottapotamas:firmware-hc-05-460800-128B:5 | 50 MHz | 460,800 baud | CLKDIV 13 | 64 (0) | 64 / 29 / 10 | baud rounding at 50 MHz: the nearest CLKDIV (13) gives 446,429 baud (-3.1 %); uart_rx waits for the next start bit only 3 ticks after the stop bit's centre, so a chip slower than the sender misses a start bit that follows with little idle; matches at CLKDIV 12 (+4.3 % from the stated baud) |
| r6:Scottapotamas:firmware-hc-05-460800-128B:6 | 50 MHz | 460,800 baud | CLKDIV 13 | 64 (0) | 64 / 29 / 10 | baud rounding at 50 MHz: the nearest CLKDIV (13) gives 446,429 baud (-3.1 %); uart_rx waits for the next start bit only 3 ticks after the stop bit's centre, so a chip slower than the sender misses a start bit that follows with little idle; matches at CLKDIV 12 (+4.3 % from the stated baud) |
| r6:Scottapotamas:uart-tests-baudrate-12B-logs-1843200-dma:2 | 100 MHz | 1,843,200 baud | CLKDIV 2 | 64 (0) | 64 / 25 / 0 | baud rounding at 50 MHz: the nearest CLKDIV (2) gives 2,083,333 baud (+13.0 %) |
| r6:Scottapotamas:art-tests-baudrate-12B-logs-1843200-poll:2 | 100 MHz | 1,843,200 baud | CLKDIV 2 | 64 (0) | 64 / 25 / 0 | baud rounding at 50 MHz: the nearest CLKDIV (2) gives 2,083,333 baud (+13.0 %) |
| r6:Scottapotamas:-uart-tests-baudrate-12B-logs-460800-dma:2 | 100 MHz | 460,800 baud | CLKDIV 13 | 64 (1) | 63 / 31 / 9 | baud rounding at 50 MHz: the nearest CLKDIV (13) gives 446,429 baud (-3.1 %); uart_rx waits for the next start bit only 3 ticks after the stop bit's centre, so a chip slower than the sender misses a start bit that follows with little idle; matches at CLKDIV 12 (+4.3 % from the stated baud) |
| r6:Scottapotamas:uart-tests-baudrate-12B-logs-460800-poll:2 | 100 MHz | 460,800 baud | CLKDIV 13 | 64 (1) | 63 / 31 / 9 | baud rounding at 50 MHz: the nearest CLKDIV (13) gives 446,429 baud (-3.1 %); uart_rx waits for the next start bit only 3 ticks after the stop bit's centre, so a chip slower than the sender misses a start bit that follows with little idle; matches at CLKDIV 12 (+4.3 % from the stated baud) |
| r6:Scottapotamas:-uart-tests-baudrate-12B-logs-921600-dma:2 | 100 MHz | 921,600 baud | CLKDIV 6 | 64 (1) | 63 / 29 / 5 | the sender runs at 933,295 baud (+1.3 % from the stated 921,600); baud rounding at 50 MHz: the nearest CLKDIV (6) gives 892,857 baud (-3.1 %); no CLKDIV near the measured baud matches either (CLKDIV 5: +13.0 %) |
| r6:Scottapotamas:-uart-tests-baudrate-12B-logs-921600-irq:2 | 100 MHz | 921,600 baud | CLKDIV 6 | 64 (1) | 63 / 29 / 4 | the sender runs at 933,380 baud (+1.3 % from the stated 921,600); baud rounding at 50 MHz: the nearest CLKDIV (6) gives 892,857 baud (-3.1 %); no CLKDIV near the measured baud matches either (CLKDIV 5: +13.0 %) |
| r6:Scottapotamas:uart-tests-baudrate-12B-logs-921600-poll:2 | 100 MHz | 921,600 baud | CLKDIV 6 | 64 (1) | 63 / 29 / 5 | the sender runs at 933,366 baud (+1.3 % from the stated 921,600); baud rounding at 50 MHz: the nearest CLKDIV (6) gives 892,857 baud (-3.1 %); no CLKDIV near the measured baud matches either (CLKDIV 5: +13.0 %) |
| r6:dekuNukem:captures-IBM-PCard-on-infoview-terminal:0-1 | 12.5 MHz | PS/2 | CLKDIV 49 | 14 (3) | 14 / 9 / 2 | host-side traffic: the harness cut 7 host-to-device frames and 12 inhibits, but sigrok still flags 3 parity errors and the chip 6 bad frames: frames the cut did not recognise as the host's |
| r6:dekuNukem:captures-glitch2:1-0 | 5 MHz | PS/2 | CLKDIV 49 | 22 (2) | 22 / 22 / 19 | host-side traffic: the harness cut 0 host-to-device frames and 23 inhibits, but sigrok still flags 2 parity errors and the chip 2 bad frames: frames the cut did not recognise as the host's |
| r6:dekuNukem:tures-host-request-read-actually-working:1-0 | 4 MHz | PS/2 | CLKDIV 49 | 0 (0) | 0 / 0 / 0 | no valid frame in the window: sigrok decodes 0 frame(s), 0 with a framing error |
| r6:dekuNukem:captures-ps2mouse-bootup:1-0 | 10 MHz | PS/2 | CLKDIV 49 | 14 (0) | 14 / 15 / 8 | host-side traffic: the harness cut 7 host-to-device frames and 21 inhibits, but sigrok still flags 0 parity errors and the chip 7 bad frames: frames the cut did not recognise as the host's |
| r6:dekuNukem:captures-timeout-too-soon-fixed:9-8 | 10 MHz | PS/2 | CLKDIV 49 | 18 (3) | 18 / 17 / 9 | host-side traffic: the harness cut 0 host-to-device frames and 26 inhibits, but sigrok still flags 3 parity errors and the chip 15 bad frames: frames the cut did not recognise as the host's |
| r6:Gustavomurta:Arduino-Mega-Serial-USB-Read-C128-ROM-01:0 | 24 MHz | 115,200 baud | CLKDIV 53 | 64 (1) | 63 / 48 / 47 | the sender runs at 117,562 baud (+2.1 % from the stated 115,200); uart_rx waits for the next start bit only 3 ticks after the stop bit's centre, so a chip slower than the sender misses a start bit that follows with little idle; matches at CLKDIV 52 (+2.4 % from the stated baud) |
| r6:Gustavomurta:Arduino-Mega-Serial-USB-Read-C128-ROM-02:0 | 24 MHz | 115,200 baud | CLKDIV 53 | 64 (1) | 63 / 48 / 46 | the sender runs at 117,563 baud (+2.1 % from the stated 115,200); uart_rx waits for the next start bit only 3 ticks after the stop bit's centre, so a chip slower than the sender misses a start bit that follows with little idle; matches at CLKDIV 52 (+2.4 % from the stated baud) |
| r6:Gustavomurta:no-Mega-Serial-USB-Read-C128-ROM-CTRL-01:0 | 24 MHz | 115,200 baud | CLKDIV 53 | 64 (1) | 63 / 53 / 53 | the sender runs at 117,567 baud (+2.1 % from the stated 115,200); uart_rx waits for the next start bit only 3 ticks after the stop bit's centre, so a chip slower than the sender misses a start bit that follows with little idle; matches at CLKDIV 52 (+2.4 % from the stated baud) |
| r6:MicrochipTech:DFU-serial-transport-client-info-command:1 | 125 MHz | 9,600 baud | CLKDIV 650 | 1 (1) | 0 / 0 / 0 | no valid frame in the window: sigrok decodes 1 frame(s), 1 with a framing error |
| r6:leonahi:vidence-20260917-rx-only-hotplug-digital:1 | 1000 MHz | 460,800 baud | CLKDIV 13 | 61 (0) | 61 / 32 / 4 | baud rounding at 50 MHz: the nearest CLKDIV (13) gives 446,429 baud (-3.1 %); uart_rx waits for the next start bit only 3 ticks after the stop bit's centre, so a chip slower than the sender misses a start bit that follows with little idle; matches at CLKDIV 12 (+4.3 % from the stated baud) |
| r6:leonahi:0917-rx-only-hotplug-with-pullup-digital:0 | 1000 MHz | 460,800 baud | CLKDIV 13 | 20 (0) | 20 / 4 / 4 | baud rounding at 50 MHz: the nearest CLKDIV (13) gives 446,429 baud (-3.1 %); uart_rx waits for the next start bit only 3 ticks after the stop bit's centre, so a chip slower than the sender misses a start bit that follows with little idle; matches at CLKDIV 12 (+4.3 % from the stated baud) |
| r6:leonahi:0917-rx-only-hotplug-with-pullup-digital:1 | 1000 MHz | 460,800 baud | CLKDIV 13 | 64 (1) | 63 / 33 / 7 | baud rounding at 50 MHz: the nearest CLKDIV (13) gives 446,429 baud (-3.1 %); uart_rx waits for the next start bit only 3 ticks after the stop bit's centre, so a chip slower than the sender misses a start bit that follows with little idle; matches at CLKDIV 12 (+4.3 % from the stated baud) |
| r6:leonahi:vidence-20260917-tx-only-hotplug-digital:0 | 1000 MHz | 460,800 baud | CLKDIV 13 | 15 (0) | 15 / 3 / 3 | baud rounding at 50 MHz: the nearest CLKDIV (13) gives 446,429 baud (-3.1 %); uart_rx waits for the next start bit only 3 ticks after the stop bit's centre, so a chip slower than the sender misses a start bit that follows with little idle; matches at CLKDIV 12 (+4.3 % from the stated baud) |
| r6:leonahi:vidence-20260917-tx-only-hotplug-digital:1 | 1000 MHz | 460,800 baud | CLKDIV 13 | 33 (0) | 33 / 21 / 6 | baud rounding at 50 MHz: the nearest CLKDIV (13) gives 446,429 baud (-3.1 %); uart_rx waits for the next start bit only 3 ticks after the stop bit's centre, so a chip slower than the sender misses a start bit that follows with little idle; matches at CLKDIV 12 (+4.3 % from the stated baud) |
| r6:leonahi:nce-20260917-tx-paired-corrected-digital:0 | 1000 MHz | 460,800 baud | CLKDIV 13 | 37 (3) | 34 / 22 / 9 | baud rounding at 50 MHz: the nearest CLKDIV (13) gives 446,429 baud (-3.1 %); uart_rx waits for the next start bit only 3 ticks after the stop bit's centre, so a chip slower than the sender misses a start bit that follows with little idle; matches at CLKDIV 12 (+4.3 % from the stated baud) |
| r6:leonahi:nce-20260917-tx-paired-corrected-digital:1 | 1000 MHz | 460,800 baud | CLKDIV 13 | 33 (0) | 33 / 21 / 7 | baud rounding at 50 MHz: the nearest CLKDIV (13) gives 446,429 baud (-3.1 %); uart_rx waits for the next start bit only 3 ticks after the stop bit's centre, so a chip slower than the sender misses a start bit that follows with little idle; matches at CLKDIV 12 (+4.3 % from the stated baud) |
| r6:leonahi:dence-20260917-tx-paired-hotplug-digital:0 | 1000 MHz | 460,800 baud | CLKDIV 13 | 15 (0) | 15 / 3 / 3 | baud rounding at 50 MHz: the nearest CLKDIV (13) gives 446,429 baud (-3.1 %); uart_rx waits for the next start bit only 3 ticks after the stop bit's centre, so a chip slower than the sender misses a start bit that follows with little idle; matches at CLKDIV 12 (+4.3 % from the stated baud) |
| r6:leonahi:dence-20260917-tx-paired-hotplug-digital:1 | 1000 MHz | 460,800 baud | CLKDIV 13 | 33 (0) | 33 / 21 / 6 | baud rounding at 50 MHz: the nearest CLKDIV (13) gives 446,429 baud (-3.1 %); uart_rx waits for the next start bit only 3 ticks after the stop bit's centre, so a chip slower than the sender misses a start bit that follows with little idle; matches at CLKDIV 12 (+4.3 % from the stated baud) |
| r6:leonahi:e-20260917-tx-paired-with-pullup-digital:0 | 1000 MHz | 460,800 baud | CLKDIV 13 | 33 (0) | 33 / 21 / 7 | baud rounding at 50 MHz: the nearest CLKDIV (13) gives 446,429 baud (-3.1 %); uart_rx waits for the next start bit only 3 ticks after the stop bit's centre, so a chip slower than the sender misses a start bit that follows with little idle; matches at CLKDIV 12 (+4.3 % from the stated baud) |
| r6:leonahi:e-20260917-tx-paired-with-pullup-digital:1 | 1000 MHz | 460,800 baud | CLKDIV 13 | 33 (0) | 33 / 21 / 7 | baud rounding at 50 MHz: the nearest CLKDIV (13) gives 446,429 baud (-3.1 %); uart_rx waits for the next start bit only 3 ticks after the stop bit's centre, so a chip slower than the sender misses a start bit that follows with little idle; matches at CLKDIV 12 (+4.3 % from the stated baud) |
| r6:leonahi:e-20260917-tx-pullup-five-cycles-digital:0 | 1000 MHz | 460,800 baud | CLKDIV 13 | 64 (1) | 63 / 40 / 4 | baud rounding at 50 MHz: the nearest CLKDIV (13) gives 446,429 baud (-3.1 %); uart_rx waits for the next start bit only 3 ticks after the stop bit's centre, so a chip slower than the sender misses a start bit that follows with little idle; matches at CLKDIV 12 (+4.3 % from the stated baud) |
| r6:leonahi:e-20260917-tx-pullup-five-cycles-digital:1 | 1000 MHz | 460,800 baud | CLKDIV 13 | 64 (0) | 64 / 40 / 11 | baud rounding at 50 MHz: the nearest CLKDIV (13) gives 446,429 baud (-3.1 %); uart_rx waits for the next start bit only 3 ticks after the stop bit's centre, so a chip slower than the sender misses a start bit that follows with little idle; matches at CLKDIV 12 (+4.3 % from the stated baud) |
| r6:leonahi:lidation-phase1-pico1-boot-460800-saleae:2 | 1000 MHz | 460,800 baud | CLKDIV 13 | 63 (1) | 62 / 28 / 9 | baud rounding at 50 MHz: the nearest CLKDIV (13) gives 446,429 baud (-3.1 %); uart_rx waits for the next start bit only 3 ticks after the stop bit's centre, so a chip slower than the sender misses a start bit that follows with little idle; matches at CLKDIV 12 (+4.3 % from the stated baud) |
| r7:f-steff:example-ASCII-ANSI-Example:6 | 125 MHz | 115,200 baud | CLKDIV 53 | 49 (0) | 49 / 34 / 19 | the sender runs at 117,888 baud (+2.3 % from the stated 115,200); uart_rx waits for the next start bit only 3 ticks after the stop bit's centre, so a chip slower than the sender misses a start bit that follows with little idle; matches at CLKDIV 52 (+2.4 % from the stated baud) |
| r7:f-steff:example-ICS-Serial-Capture-example:6 | 125 MHz | 1,875,000 baud | CLKDIV 2 | 64 (1) | 63 / 4 / 1 | baud rounding at 50 MHz: the nearest CLKDIV (2) gives 2,083,333 baud (+11.1 %) |
| r7:f-steff:example-ICS-Serial-Capture-example:7 | 125 MHz | 1,875,000 baud | CLKDIV 2 | 64 (0) | 64 / 17 / 6 | baud rounding at 50 MHz: the nearest CLKDIV (2) gives 2,083,333 baud (+11.1 %) |


## RTL

12 wires were run on the RTL under Verilator 5.052 and cocotb 2.0.1 on
2026-12-09: 5 UART, 4 SPI, 2 WS2812 and 1 PS/2, from 12 sources. Each wire
uses the same window as the model run (`pemu.realrx export`). The full
chip (`test/tb.v`) is loaded and configured over its SPI host port, bit by
bit, and the chip is reset between wires. In total that is 2.27 M clocks
and 260 s.

- For all 12 wires, the RTL's received words equal the model's word for
  word (557 words).
- 11 wires match sigrok. The 12th, a dutchmate 460,800-baud wire, was chosen
  because it fails on the model. It fails on the RTL in exactly the same
  way (3 of 15 bytes), so the failure belongs to the configuration (CLKDIV
  13 is 3.1 % slow), not to the model.

The test asserts RTL = model only. Whether a wire matches sigrok is the
model run's result above.

## Checked with the real sigrok-cli

The `realrx` job of `.github/workflows/sigrok.yaml` repeats the model run
on GitHub and judges it with the real sigrok-cli. It runs only when
dispatched by hand (`gh workflow run sigrok.yaml -f realrx=true`). The job:

1. fetches the captures by SHA-256 at their pinned commits. Round 7's
   copyleft group is not fetched, and no capture is committed.
2. cuts the same windows, runs the model, and writes each window as a sigrok
   session file (`run --sr`).
3. builds sigrok-cli 0.7.2 against libsigrokdecode at the pinned commit
   71f4514 and decodes every window with it (`judge`).

A window passes only if all of these hold:

- every annotation sigrok-cli prints is identical to the stand-in's;
- the bytes taken from sigrok-cli's annotations give the same verdict
  against the chip's bytes as the stand-in's bytes.

The job then recounts both headline numbers from sigrok-cli's bytes.

First run: GitHub Actions run 48286645773, 2026-12-09, commit 733d8b8d,
green. It used sigrok-cli 0.7.2 with libsigrokdecode
0.6.0-git-71f4514 (Python 3.12.3) on ubuntu-24.04. The job log shows:

- All 142/142 windows give annotations identical to the stand-in's, with
  the same bytes and the same verdict.
- sigrok-cli decodes 6,613 bytes.
- 100/142 match at the nominal-baud divider.
- 124/140 match with the divider set from the measured baud.
- By protocol: UART 59/95, SPI 28/28, PS/2 8/14, WS2812 5/5 (nominal
  divider).

The numbers in "Result" therefore hold with the real sigrok-cli as judge.

## Run it

    cd sw
    python3 -s -E -m pemu.nn.r6data fetch ROOT/r6_data          # downloads at pinned commits, SHA-256 checked
    python3 -s -E -m pemu.nn.r7data fetch ROOT/r7_data
    PEMU_NN_DATA=ROOT python3 -s -E -m pemu.realrx list          # every wire, scope and configuration
    PEMU_NN_DATA=ROOT python3 -s -E -m pemu.realrx run -j 4      # ~30 min on 4 cores; build/realrx/results.json
    python3 -s -E -m pemu.realrx report ../build/realrx/results.json
    python3 -s -E -m pemu.realrx export ../build/realrx/results.json --ids ID,... --out ../build/realrx/rtl_stim.json
    cd ../test && make SIM=verilator COCOTB_TEST_MODULES=test_realrx_rtl REALRX_STIM=$PWD/../build/realrx/rtl_stim.json
    PEMU_NN_DATA=ROOT python3 -s -E -m pemu.realrx run -j 4 --sr OUT   # also each window as OUT/*.sr + manifest
    python3 -s -E -m pemu.realrx judge OUT/manifest.json --cli sigrok-cli   # the real sigrok-cli as judge
