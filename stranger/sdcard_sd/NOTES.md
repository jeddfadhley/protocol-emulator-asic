# sdcard_sd on PEMU

**Claimed grade: pass.**

Judge's last output line:

    sdcard_sd: PASS  (30395 clocks, decoder sdcard_sd)

I also ran the scenario on 60 other rng seeds (`.tmp/seeds.py`), and all 60 passed.
The second judge (real sigrok-cli) could not run here because `sigrok-cli` is not
installed. `judge.py --export` wrote the trace, but `pemu.sigrok_cli compare`
fails with FileNotFoundError.

## Firmware

`sd_host.pasm` is the SD-mode host on engine 0. It assembles to **36 instructions**.

- CLK is on pin 8 (uo_out[0]) and is driven by side-set. It idles low, and one
  SD clock is 12 system clocks or more (CLKDIV 1, 3 ticks low and 3 high).
- CMD is on pin 0 (uio[0]). The engine drives it with `set pindirs, 1` for the
  command token and releases it (pulled up) for the card's reply.
- The engine shifts out the 48-bit token. The CRC unit (`CRC_OUT`, CRCPOLY
  0x1200) computes CRC7 over the first 40 bits, and the engine sends it with
  `mov osr, crc`, followed by the end bit.
- After the token, the engine keeps clocking while it waits for the card's
  start bit, for up to 63 clocks. It then clocks in the 48- or 136-bit reply
  and pushes it to the host in 16-bit words.
- Every transaction ends with 8 idle clocks (N_CC).

## What the host does besides feeding data

- **Setup:** loads and configures the engine, and sets PIN_OUT[0]=1 so that
  driving CMD starts high.
- **Per command:** pushes 3 words: the index with start and transmission bits,
  the argument, and the expected reply length. It does not compute the CRC.
- **Replies:** drains each reply and checks it against what the card sent.
  This is a self-check, not something the protocol needs.

The card side is a stimulus model in attempt.py (`SdCard`, a gpio device). It:
- samples CMD on rising CLK edges;
- checks each received token bit for bit, including the chip's CRC7;
- answers 2–8 clocks later, changing CMD after falling edges.

The card's replies (and their CRC7) are computed in Python. That is the other
side of the link, not the host helping the controller.

## Decisions (unsure points)

- **Commands only from the set {0, 2, 3, 7, 8, 9, 10}.** For every R1 reply,
  the decoder emits annotations named `reg_status_address_error`,
  `..._com_crc_error` and so on, whatever the status bits are. The judge fails
  any annotation whose name contains "error". So no command answered with R1
  can appear, and that includes CMD55, so ACMDs are out too. The remaining
  commands give:
  - CMD0: no reply.
  - CMD2/9/10: R2.
  - CMD3: R6.
  - CMD8: R7, which echoes the argument's low 12 bits.
  - CMD7: the decoder expects R6. The card sends an R1b-layout token (index 7
    plus status), which has the same 48-bit shape.

  Index and argument are random from rng.
- **Annotation class `field-arg`.** It holds each command's argument as
  `Argument: 0x%08x`. Replies also emit this class: `Argument: 0x...` for
  R6/R7 and `Argument` for R2. The expected list therefore interleaves both,
  in time order. I checked by hand that `field-cmd` and `field-crc` look right.
  The card's bit-exact check covers the index and CRC in every run.
- **At least one clock after each token.** The decoder spends one rising CLK
  edge in its HANDLE_CMD state after every command token, so a start bit on
  the very next edge would be lost. The firmware's 8 idle clocks and the
  card's delay of 2 or more clocks handle this.

## Hard, missing or unclear in the manual

- **isa.md 2.3 (CRC unit).** It says "every completed `OUT dst, 1` feeds its
  bit" but does not say whether this applies to every destination (x, y, null)
  or only to pins. I relied on it applying only to n = 1, which is what the text
  says: the 8-bit `out y, 8` that reads the reply length does not disturb the
  CRC. This worked.
- **isa.md section 1 and programming.md.** Neither says outright that a bench
  `gpio` device can pull a uio pin low against a driven-high pin. I read this
  in `periph.resolve` instead (wires = chip & ~dev_low). The firmware never
  drives while the card does.
- **isa.md 2.4 / PUSH.** It does not say clearly what a plain `push` does with
  an empty ISR. In the model it pushes a 0 word, so a 48-bit reply arrives as
  3 words plus a 0. The host expects that.
- **The input synchronizer delay** (section 1, clarification 1) sets how long
  CLK must stay low. I chose 6 system clocks low, which leaves the card model
  (1 clock of device latency) plus the synchronizer (2) enough margin.
