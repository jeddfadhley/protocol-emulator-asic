# Make a chip speak a protocol: volunteer guide

Thank you for helping. You will program a small chip you have never seen. Nobody will explain it to you. That is the point of the test: it checks whether the chip's manual is good enough on its own.

You do not need to know assembly. You need to be comfortable with Python and with reading a technical document.

## What you will do

1. **Before the day, about 15 minutes.** Install Python and run a setup check. Help with this part is fine.
2. **On the day, at most 3 hours.** You get a second zip with the manual and a one-page task sheet, `TASK.md`. It names one protocol, chosen at random. You write a short program for the chip that sends that protocol, plus a small Python file that feeds it data.
3. **Hand in once.** You send your work folder. A hidden test then checks it on a simulation of the chip.

A partial result is a fine result. So is "this does not fit, because...". An honest note is worth more than a guess.

## Setup (before the day)

You need Python 3.10 or newer. Nothing else is installed.

| System | Install | Run the check from the unzipped folder |
|---|---|---|
| macOS | Get Python 3.12 or newer from python.org. The `python3` that comes with macOS is too old. | `python3 selfcheck.py` |
| Windows | Get Python 3.12 or newer from python.org. Tick "Add python.exe to PATH" in the installer. | `py selfcheck.py` |
| Linux | Most systems have it. Check with `python3 --version`. | `python3 selfcheck.py` |

To open a terminal in the folder: on macOS, type `cd ` in Terminal and drag the folder in. On Windows, right-click inside the folder and choose "Open in Terminal".

The check should end with `SELFCHECK OK`. If it does not, send the organiser the whole output. This is the only help on offer, and it is logged.

## On the day

Unzip the session kit. In it you will find:

| File | What it is |
|---|---|
| `TASK.md` | your task: the protocol, the pins, the timing, and what the test checks |
| `docs/isa.md`, `docs/programming.md` | the chip's manual |
| `sw/pemu/` | the assembler and a clock-exact model of the chip, in Python |
| `stranger/kit/run_handin.py` | runs your work on the model and records the pins |
| `stranger/<protocol>/` | empty. Your work goes here, and only here. |

Write three things in `stranger/<protocol>/`:

- `handin.py` with `async def setup(bench)` and `async def send(bench, msg)`, and optionally `async def finish(bench)`. `TASK.md` says what each must do.
- One or more `.pasm` files: the chip's program, in the assembly language of `docs/isa.md`. The protocol's bits and timing must come from this program, not from Python.
- `NOTES.md`: the result you claim, your program's instruction count, how you checked it, what was hard or unclear in the manual and in which section, and any decision you were unsure about.

Only `docs/isa.md`, `docs/programming.md` and `sw/pemu/` come from the chip's project. Any other file, program, tool or link the manual names is left out on purpose. Do not look for it.

## The Python side

Read `selfcheck.py` first. It is a working example of loading a program, configuring an engine, starting it and running clocks. Nothing else in the kit shows that.

- The `bench` your functions receive is defined in `sw/pemu/bench.py` and `sw/pemu/hostapi.py`. The engine settings (`EngineConfig`) are in `sw/pemu/host.py`.
- The model's clock moves only while your code awaits a bench call. `setup()` may run clocks with `await bench.run(n)`.
- Each host write takes one clock on the model. A word pushed into a full TX FIFO is lost. `bench.send()` waits for room. Reads do not count toward the host-word limit in `TASK.md`, but each read takes 3 clocks on the model.
- The runner starts in the kit's top folder. So load your `.pasm` with `os.path.join(os.path.dirname(os.path.abspath(__file__)), "yours.pasm")`.
- `from pemu import ...` works inside `handin.py`, because the runner puts `sw/` on the path. To run the assembler by hand, `cd sw` first, then run `python3 -m pemu.asm ../stranger/<protocol>/yours.pasm`. Its `--timing` option needs a file that is not in the kit.

## How to test

Work in the kit's top folder, the one that holds `README.md` and `TASK.md`. Make a folder `.tmp` there for your test files. Write `.tmp/msgs.json` with a few messages in the form `TASK.md` describes:

```
[{"msg": [1, 2, 3], "bits": 24}]
```

`bits` is the message's payload bits, as `TASK.md` counts them. The runner uses it for the host-word limit. The real judge works it out itself, so a wrong value only fools your own check. If the runner stops with a long `JSONDecodeError`, `msgs.json` is empty or not valid JSON: it must be a list of `{"msg": ..., "bits": ...}`. Then run:

```
python3 stranger/kit/run_handin.py <protocol> .tmp/msgs.json --trace .tmp/trace.txt --tail 10000
```

Use `py` instead of `python3` on Windows. If `TASK.md` gives an idle time after `finish()`, set `--tail` to it. Otherwise the runner's default of 1,000 clocks is fine.

- **Speed.** The model runs 40,000 to 60,000 clocks per second. A dozen long messages take about a minute. Start with one or two short ones.
- **The trace.** `trace.txt` has one line per pin change: the clock, then the pins in hex. `uo_out[0]` is bit 8, so `(value >> 8) & 1`. `uo_out[1]` is bit 9, and so on. Ignore the low byte, which shows the unused `uio` pins.
- **Where it ends.** The trace's last line is the last change, not the end of the recording. The runner prints the total clocks on screen.
- **Checking.** Nothing in the kit decodes the protocol, so you check the waveform yourself. A small Python checker written from `TASK.md` is a good way.

## How to hand in

Zip the folder `stranger/<protocol>/` and send it to the organiser. The first zip you send is the one that counts. Hand in by the end of 3 hours, even if it is unfinished. Add the time you started and the time you stopped to `NOTES.md`.

## The rules

- **On your own.** No help from anyone on the chip, the manual, the protocol or your code. The organiser will only answer setup questions, and will reply "decide, and write down why" to anything else.
- **No AI tools.** No ChatGPT, Claude, Copilot or AI completion in your editor. Please switch these off.
- **What you may read:** the kit, Python's own documentation, and the public spec named at the top of `TASK.md`. Nothing else about this chip or project. Please do not search the web for it or open links to it.
- **What you may use:** any editor, a calculator, paper.
- At hand-in, list in `NOTES.md` every web page you used.

## Your privacy

You are anonymous by default. The results will say "a volunteer". You can choose to be named instead, and you can change your mind until the results are published. Your code and notes are published. Your name, email and any personal details are never put in them. Please leave your name out of `NOTES.md` and your code.
