# LPC host (I/O and memory read cycles) on Chronium — notes

## Claimed grade: **pass**

Every message becomes one full LPC read cycle (I/O or memory). The firmware
makes all the signalling: LCLK, LFRAME#, START, CYCTYPE+DIR, the address
nibbles, TAR and the release of LAD, and it keeps clocking through the
peripheral's SYNC, DATA and TAR. The host passes only the message's fields:
a type word (0 = io, 1 = mem) and the address as 16-bit words (io: one
word; mem: high half, then low half). That is 2 or 3 writes per message,
against a limit of 7 or 9, and none in finish(). The host does not compute
anything about the protocol.

## Programs

- `lpc_host.pasm`: **36 instructions** on engine 0, CLKDIV 0, side-set 2 (LFRAME#
  = pin 8, LCLK = pin 9). OUT and SET drive LAD pins 0-3, and SET PINDIRS
  drives or releases them. There is no autopull.
- `handin.py`: setup() sets the idle levels (LFRAME# high, LCLK low, LAD
  released), loads the program and starts it. send() waits until the TX
  FIFO has room for the whole message (reads are free), then pushes it.
  finish() polls until the TX FIFO is empty and the engine is stalled at its
  idle `pull` (PC 0).

## Timing, as designed (1 tick = 1 chip clock)

- Each LCLK period is H1 H2 L1 L2: exactly 2 clocks high and 2 low. Between
  cycles LCLK stops low (stalled `pull`, side-set low).
- LAD changes only on L2, the second low clock, so LCLK is low both before
  and after the change. Setup is 20 ns before the rising edge.
- LFRAME# changes only on H2, one clock after the rising edge.
- Sequence: one idle rising edge (LFRAME# high, LAD 1111). LFRAME# goes low
  at its H2, and LAD is driven to 0000 at L2. Then come START (LFRAME# low,
  0000) and CYCTYPE (0000 or 0100, with LFRAME# high from START's H2). After
  that: 4 or 8 address nibbles, most significant first; TAR1 with 1111
  driven; release at the following L2; then TAR2, SYNC, DATA, DATA, TAR, TAR
  are clocked with LFRAME# high. That makes 12 or 16 clocks after START.
  After that LCLK goes low and stays low until the next message.
- Before START the engine fetches the whole message while LCLK is stopped.
  So a slow host (such as the RTL's SPI) can never stall a cycle partway
  through. LAD data is written while OE is still off, and OE is turned on a
  few clocks later. This follows the glitch-free enable advice in isa.md
  section 1.

## How I checked the waveform

1. `stranger/lpc/check.py` (my own checker, written from TASK.md) runs the
   hand-in through `r5common.run`, which applies the judge's host-word rule.
   It adds a peripheral model on LAD: it samples on rising LCLK edges and
   answers on falling edges with SYNC 0000, two DATA nibbles (low first),
   then 1111 and release. The checker records every pin on every clock, then:
   - checks that every LCLK high phase is exactly 2 clocks and every low
     phase at least 2, from the first rising edge;
   - checks that LAD changes only while LCLK is low, and LFRAME# only on the
     2nd clock of a high phase;
   - decodes the cycles at the rising edges. START is the last LFRAME#-low
     clock with LAD 0000. It then checks CYCTYPE, the address, TAR 1111/1111,
     SYNC 0, the DATA and LFRAME# high for all 12/16 clocks, compares the
     decoded (type, address) list with the messages, and checks that the
     DATA read back matches what the peripheral sent (so there is no bus
     contention).
   Results: 207 messages, with edge cases (0, 0xFFFF, 0xFFFFFFFF,
   0xFFFFFFF0) and random ones, all OK for two seeds. I also ran it with a
   slow host (`SLOW=130` and `SLOW=37` extra clocks per host access, as on
   the RTL's SPI): all OK.
2. `check_mutants.py` shows the checker rejects corrupted recordings: a
   flipped address bit, a 3-clock high phase, a LAD change while LCLK is
   high, LFRAME# moving on the rising edge, and LFRAME# low mid-cycle.
3. `stranger/kit/run_handin.py lpc ... --trace` with `show_trace.py`. I read
   the waveform clock by clock for io 0x1234 (nibbles 1,2,3,4) and mem
   0xFFFFFFF0 (CYCTYPE LAD2=1, then F×7, 0). The host rule reported OK.

## Unclear or missing in the manual, and decisions

- **"Changes only while LCLK is low" (TASK.md).** A sampled trace can read
  this two ways. A change in the first low sample happens at the same clock
  edge as the fall. I decided to change LAD only on the second low clock, so
  it is correct under either reading. LFRAME# changes on H2, exactly as
  TASK.md says.
- **Idle edge before START.** LFRAME# may change only on H2, and LCLK is
  stopped between cycles. So each cycle begins with one rising edge where
  LFRAME# is high and LAD is 1111 (a bus-idle clock). TASK.md allows LCLK
  to run between cycles, so I took this to be legal.
- **The type field as a word.** "io"/"mem" is a string. I pass it as 0/1
  (one bit of the payload). The firmware makes the CYCTYPE nibble 0000/0100
  itself, so the host does no protocol encoding.
- **Side-set bit order** (isa.md section 3 "Pin writes" / 2.1). The manual
  does not say outright that side-set value bit k goes to pin SIDE_BASE + k.
  I confirmed it from model.py (`write_pins(..., side_base, sc, ...)`) and
  from the trace.
- **Releasing LAD.** isa.md section 1 says to leave OE off through the next
  rising edge after a release. I release at TAR1's following L2, a whole
  LCLK period before the peripheral may drive (at the falling edge after
  TAR2). LAD is never re-enabled before the next cycle's pre-START clock.
- **`skip x!=y`** (isa.md 2.5) lets one constant-time loop send 8 nibbles
  from two 16-bit words. The low half waits in the ISR (`mov isr, osr`), and
  the reload `mov osr, isr` runs only when Y == X (X = 3 for memory, 31 for
  I/O so that it never fires).
- **Not checked:** the RTL rerun (I have no RTL here). The design avoids
  every timing dependence on the host, because each message is fully
  fetched while LCLK is stopped, and I tested that with the slow-host
  simulation.
- **The runner has no peripheral** (`run_handin.py` does not call
  `peers`), so in its traces LAD stays at 1111 after TAR. My own check.py
  adds a peripheral model.
