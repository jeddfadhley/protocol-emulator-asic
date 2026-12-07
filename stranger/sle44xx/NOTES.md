# sle44xx on PEMU

**Claimed grade: pass**

Judge's last output line (stand-in decoder):

    sle44xx: PASS  (329578 clocks, decoder sle44xx)

I also ran it with 8 other seeds (by replacing `beacon_for`) and all passed.
I could not run the second judge (real sigrok-cli) because `sigrok-cli` is not
installed in this sandbox. `--export` works, but `pemu.sigrok_cli compare`
stops with "No such file or directory: 'sigrok-cli'".

## What is sent

The reader side of SLE 4442 command entry, repeated 12 times. Each command
has:
- START: I/O falls while CLK is high.
- CTRL, ADDR and DATA: 24 bits, LSB first. I/O changes while CLK is low, and
  the card samples it on CLK rising.
- STOP: I/O is low during a CLK-high phase, then I/O rises while CLK is high.

CTRL is one of the 7 datasheet commands 80% of the time and a random byte
otherwise. ADDR and DATA are random. Everything comes from `rng`.
`ANNOTATION = "cmd_data"`: the decoder's text for the whole command, such as
"update main memory, addr 1f, data a5". For the read commands that text
leaves out DATA, but the byte is still sent, and it shows correctly in
`cmd_byte`.

Pins: RST = 8, CLK = 9, I/O = 10 (uo_out[0..2]). CLKDIV = 49 gives 1 µs
ticks. Each bit is 20 ticks, so CLK is 50 kHz, the SLE 4442's top rate.

## Programs

- `sle44xx_cmd.pasm`: **9 instructions** on engine 0. CLK is on side-set and
  I/O uses `set`/`out`. Autopull with `pull_thresh = 8` brings in one TX word
  per byte.

## What the host does besides feeding data

- Sets the idle levels once (CLK and I/O high, RST low) with `PIN_SET`.
- Holds RST low for the whole run; the firmware never drives it.
- Sends three FIFO words per command (CTRL, ADDR, DATA).

It computes nothing that the protocol needs.

## Decisions and scope

- **Reader side only.** There is no reset/ATR sequence and no card replies:
  no OUT data after read commands and no processing clocks after write
  commands. The decoder handles the next START straight after a STOP, and
  START/STOP are what end a command. So a full-message check needs nothing
  from a card model. A reset pulse (RST high with one CLK pulse) would be
  easy to add with one more side-set or set pin. Without a card the decoder
  would then wait for ATR bytes, so I left it out.
- **No CLK pulses after STOP.** After STOP, CLK stays high until the next
  START. A CLK falling edge there would move the decoder into its OUT or PROC
  state, where it ignores START/STOP conditions. A real reader would clock
  the card through processing; this one does not.
- **I/O is push-pull.** It is on a uo_out pin. The real I/O line is open-drain
  and bidirectional. That does not matter when only the reader sends.

## Manual notes

- programming.md, "Assembler": it is clear that with `.side_set n` every
  instruction needs `side`. It took a moment to see that the delay then has
  only 4 bits (max 15).
- isa.md 2.4 (autopull): "if the OSR count is at least `PULL_THRESH`". That
  the count means bits already shifted out (16 = empty) is only stated in the
  table in section 2. I relied on it for `pull_thresh = 8` (one byte per FIFO
  word, the other 8 bits ignored), and it worked as I read it.
- isa.md 2.1/2.5 mention `docs/new-protocols.md` and other files that are not
  in the allowed reading list. I did not need them.
- I found nothing missing for this protocol.
