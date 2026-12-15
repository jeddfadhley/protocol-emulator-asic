#!/usr/bin/env python3
"""Random three-engine firmware vs Verilator, with physical SPI transactions.

python test/fuzz_programs.py --seed 71 --programs 20 --out fuzz-results
python test/fuzz_programs.py --seed 71 --hours 3 --out overnight
python test/fuzz_programs.py --replay overnight/rtl-71.json
Each seed is a separate power-up. --clocks counts run clocks after the loader.
"""
import argparse
import itertools
import json
import os
import random
import re
import string
import struct
import subprocess
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "sw"))
from pemu import asm, host, model as m

INPUT = struct.Struct("<HHBB")
TRACE = struct.Struct("<27H")


def instruction(rng, length, sc):
    """Sample the canonical ISA space, biased towards short delays and live branches."""
    while True:
        op = rng.choice((0, 1, 2, 3, 4, 4, 5, 5, 6, 7, 7))
        operand = rng.randrange(256)
        if op in (0, 6):
            dest = rng.randrange(min(length, 64))
            op = 6 if dest >= 32 else 0
            operand = (operand & 224) | (dest & 31)
        elif op == 1 and rng.randrange(5):
            operand |= 16
        elif op == 4:
            if rng.randrange(2):
                operand &= 224
            else:
                operand |= 16
                if operand & 15 >= (6 if operand & 128 else 14):
                    continue
        sd = rng.randrange(1 << sc) << (5 - sc)
        if rng.randrange(4) == 0:
            sd |= rng.randrange(1 << (5 - sc))
        text = asm.disassemble(op << 13 | sd << 8 | operand, sc)
        if not text.startswith(".word"):
            return text


def decorate(rng, text, sc):
    return text + (f" side {rng.randrange(1 << sc)}" if sc else "")


def make_case(seed, clocks):
    rng = random.Random(seed)
    engines = []
    flag = rng.randrange(8)
    owner = rng.randrange(m.ENGINES)
    for i in range(m.ENGINES):
        sc = rng.randrange(4)
        n = rng.randrange(36, 83)
        lines = [instruction(rng, n, sc) for _ in range(n)]
        # Correlate *some* instructions across programs. The first block
        # exercises contention before a random jump or blocking FIFO can park an engine.
        prefix = [f"set x, {rng.randrange(1, 32)}", "mov isr, x", "push noblock",
                  "pull noblock", f"{'set' if i == 0 else 'clr'} flag, {flag}",
                  "skip xodd", "mov pins, x late"]
        if i == owner:
            prefix += ["mput mac.pw, x", "mput mac.wr, x",
                       f"mput mac.{rng.choice(tuple(asm.MAC_CMDS))}, y", "mget y, mac.res"]
        else:
            prefix += [f"wake flag {flag}", f"wait {rng.randrange(2)} flag {flag} timeout"]
        lines[:len(prefix)] = [decorate(rng, s, sc) for s in prefix]
        engines.append(dict(side=sc, pindirs=bool(rng.randrange(2)), lines=lines,
                            trap=rng.randrange(len(prefix), n), div=rng.choice([0, 0, 1, 2]),
                            pinmap=rng.getrandbits(16), pincfg=rng.getrandbits(16) & 0xf47f,
                            shift=rng.getrandbits(16), timeout=rng.randrange(1, 10),
                            x=rng.getrandbits(16), y=rng.randrange(8)))
    spi = []
    for frame in range(clocks // 208):
        addr = rng.choice([m.A_FLAGS, m.A_PIN_OUT, m.A_PIN_OE, m.A_FLAG_SET,
                           m.A_RAM_DATA, m.A_DMA0, m.A_DMA1, m.A_BANK, m.A_MAC_CTRL,
                           0x4f, 0x5f, 0x49, 0x5a, rng.randrange(64)])
        data = rng.getrandbits(16)
        if addr < 64:
            data = asm.assemble(instruction(rng, 64, 0)).code[0]
        spi.append([addr, data, bool(frame % 2)])  # alternate writes and reads
    return dict(seed=seed, clocks=clocks, engines=engines, spi=spi, owner=owner,
                ram=[rng.getrandbits(16) for _ in range(16)], loopback=bool(rng.randrange(2)),
                dma=[(rng.randrange(16), rng.randrange(2, 32), bool((i + seed) % 2))
                     for i in range(m.ENGINES)])


def program(e):
    header = f".side_set {e['side']}" + (" pindirs" if e["pindirs"] else "")
    return asm.assemble("\n".join([header, f".trap {e['trap']}", *e["lines"]]))


def setup(case):
    writes = []
    for i, e in enumerate(case["engines"]):
        p = program(e)
        if not p.code:
            continue
        writes.extend(host.load_writes(i, p))
        regs = [e["div"], p.prog_reg(0), e["pinmap"],
                e["pincfg"] | p.side_count << 7 | int(p.side_pindir) << 9,
                e["shift"], e["timeout"], p.trap_reg(), 0x1021, 0xffff, e["x"], e["y"]]
        writes.extend(host.banked(i, [(m.engine_base(i) + k, v) for k, v in enumerate(regs)]))
    writes += [(m.A_RAM_DATA, v) for v in case["ram"]]
    for i, (addr, count, rx) in enumerate(case["dma"]):
        reg = m.A_DMA0_ADDR + 2 * (i % 2)
        writes += host.banked(i, [(reg, int(rx) << 15 | addr), (reg + 1, count)])
    mask = sum(1 << i for i, e in enumerate(case["engines"]) if e["lines"])
    return writes + [(m.A_MAC_CTRL, 4 | case["owner"])] + host.start_writes(mask, case["loopback"])


def stimulus(case):
    # Independent pin RNG: shrinking firmware doesn't move any runtime stimulus.
    rng = random.Random(f"pins-{case['seed']}")
    rows = [(0x1000, 0, 0, 0)] * 2
    rows.extend((0x1000, data, addr, 3) for addr, data in setup(case))
    start = len(rows)
    spi_bits = []
    events, samples = {}, {}
    for addr, data, read in case["spi"]:
        frame = len(spi_bits)
        spi_bits += [1] * 8
        word = (int(read) << 23) | (addr << 16) | data
        for bit in range(23, -1, -1):
            value = ((word >> bit) & 1) << 2
            spi_bits += [value] * 4
            if read and bit < 16:
                samples[start + len(spi_bits)] = bit
            spi_bits += [value | 2] * 4
        # Mode 0 synchronizer: read commits two clocks after the last SCK
        # rise. Registered writes reach the core one more clock later.
        base = start + frame
        events[base + 196 + (2 if read else 3)] = (4 if read else 1, addr, data, False)
        if read:
            # The fall after the last command bit loads the read word. Hold
            # CS low through the final fall, which can speculatively load
            # another word (including RAM pre-read) but cannot commit it.
            for offset, trailing in ((72, False), (200, True)):
                events[base + offset + 1] = (8, addr, 0, trailing)
                events[base + offset + 2] = (2, addr, 0, trailing)
        spi_bits += [0] * 4 + [1] * 4
    for t in range(case["clocks"]):
        spi = spi_bits[t] if t < len(spi_bits) else 1
        rows.append((rng.getrandbits(16) & 0x8fff | spi << 12, 0, 0, 1))
    return rows, start, events, samples


def expected_write(core, strobe, addr, data):
    if strobe & 1 and addr == m.A_RAM_DATA:
        return (core.ram_addr, data), 'host_writes'
    if strobe & 8 and addr == m.A_RAM_DATA:
        return (65535, 0), None
    fifo = core.block_engine(addr) if addr & 0x6f == 0x4f else None
    channel = core._dma_grant(fifo if strobe & 1 else None, fifo if strobe & 4 else None)
    if channel is not None:
        ch = core.dch[channel]
        if ch.rx:
            return (ch.addr, core.engines[channel].rxf[0]), 'dma_rx_writes'
        return (65535, 0), 'dma_tx_reads'
    else:
        req, we, a, d = core.mac.request()
        if req and we:
            return (a, d), 'mac_writes'
        if req:
            return (65535, 0), 'mac_reads'
    return (65535, 0), None


def simulate(exe, case):
    rows, start, events, samples = stimulus(case)
    raw = subprocess.run([exe], input=b"".join(INPUT.pack(*row) for row in rows),
                         stdout=subprocess.PIPE, check=True).stdout
    if len(raw) != len(rows) * TRACE.size:
        raise RuntimeError(f"Verilator produced {len(raw)} bytes for {len(rows)} clocks")
    core = m.Core()
    coverage = Counter()
    read_word = 0
    for t, (row, trace) in enumerate(zip(rows, TRACE.iter_unpack(raw))):
        pins, load_data, load_addr, mode = row
        (bus, bus_data, rd, miso, wa, wdata, iwe, ia0, id0, ia1, id1, ia2, id2,
         issue, annul, timeout, early, late, pin_out, oe, flags, status, lvl, lvl_hi, *pcs) = trace
        reset = not (mode & 1)
        if mode == 3:
            strobe, addr, wd = 1, load_addr, load_data
        else:
            strobe, addr, wd, trailing = events.get(t, (0, 0, 0, False))
            if trailing and not m.is_port(addr, core.bank):
                addr = (addr + 1) & 127
            if strobe == 8 and addr != m.A_RAM_DATA:
                strobe = 0
        checks = {"bus_strobes": (strobe, bus & 15)}
        if strobe:
            checks["bus_addr"] = (addr, bus >> 4)
        if strobe == 1:
            checks["bus_data"] = (wd, bus_data)
        if t >= start and strobe in (1, 4):
            coverage["spi_reads" if strobe == 4 else "spi_writes"] += 1
        if t in samples:
            checks["miso"] = (read_word >> samples[t] & 1, miso)
        ram, port_use = expected_write(core, strobe, addr, wd)
        if reset:
            ram, port_use = (65535, 0), None
        if port_use:
            coverage[port_use] += 1
        checks["ram_write"] = (ram, (wa, wdata))
        mask = core.imem_sel if strobe == 1 and addr < 64 and not reset else 0
        payload = (core.imem_page * 64 + addr, wd)
        imem = tuple(payload if mask & (1 << i) else (0, 0) for i in range(3))
        checks["imem_write"] = ((mask, imem), (iwe, ((ia0, id0), (ia1, id1), (ia2, id2))))
        prev_ram = core.ram
        result = core.clock(pins >> 8, pins & 255, we=strobe & 1, re=strobe & 2,
                            rc=strobe & 4, pre=strobe & 8, addr=addr, wdata=wd, rst_n=not reset)
        if strobe & 2:
            read_word = result
            checks["read_data"] = (result, rd)
        # Core copies RAM even for an idempotent write. Cross-check the
        # transaction oracle against the actual model update on every clock.
        if (core.ram is not prev_ram) != (ram[0] != 65535) or (
                ram[0] != 65535 and core.ram[ram[0]] != ram[1]):
            raise RuntimeError(f"RAM oracle disagrees with model at clock {t}")
        levels = sum((len(e.txf) | len(e.rxf) << 3) << (6 * i) for i, e in enumerate(core.engines))
        engine_status = sum((e.status() >> 11 & 15) << (4 * i) for i, e in enumerate(core.engines))
        # A pad whose output enable is off reaches no pin (uio_oe; pins 8-15 are
        # always driven): compare only driven pads. The enables themselves are
        # compared in full ("oe"), and so is the PIN_OUT register ("pin_out").
        driven = 0xFF00 | (core.pin_oe & 0xFF)
        checks.update(status=(engine_status, status), pad_rise=(core.pad_early() & driven, early & driven),
                      pad_fall=(core.pin_out & driven, late & driven),
                      pin_out=(core.pin_out, pin_out), oe=(core.pin_oe, oe), flags=(core.flags, flags),
                      fifo_levels=(levels, lvl | lvl_hi << 16), pc=([e.pc for e in core.engines], pcs))
        coverage["clocks"] += 1
        coverage["execution_clocks" if t >= start else "setup_clocks"] += 1
        for k, (want, got) in checks.items():
            if want != got:
                return dict(clock=t, phase_clock=t-start, signal=k, model=want, rtl=got, pc=pcs), coverage
        if wa != 65535:
            coverage["packet_writes"] += 1
        coverage["annuls"] += annul.bit_count()
        coverage["timeouts"] += timeout.bit_count()
        for i in range(3):
            nibble = issue >> (4 * i) & 15
            if nibble & 8:
                coverage[f"opcode_{nibble & 7}"] += 1
    return None, coverage


def build(tmp):
    src = ROOT / "src"
    obj = tmp / "obj"
    subprocess.run(["verilator", "--cc", "--exe", "--build", "-j", "2", "--top-module",
                    "fuzz_top", "--Mdir", obj, "-Wno-fatal", "-Wno-WIDTH", f"-I{src}",
                    HERE / "fuzz_top.v", *sorted(src.glob("pe_*.v")), HERE / "fuzz_trace.cpp"],
                   check=True)
    return obj / "Vfuzz_top"


def remove_lines(case, idx, first, size):
    # Remap immediate jumps and the trap within the first page. Computed PC
    # and page overrides are left intact; every candidate must actually replay.
    e = case["engines"][idx]
    lines = e["lines"]
    new = lines[:first] + lines[first + size:]
    def moved(old):
        return max(0, min(len(new) - 1, old if old < first else max(first, old - size)))
    for j, line in enumerate(new):
        match = re.match(r"(jmp (?:[^,]+, )?)([0-9]+)(.*)$", line)
        if match and len(lines) <= 64:
            new[j] = match[1] + str(moved(int(match[2]))) + match[3]
    engines = list(case["engines"])
    engines[idx] = dict(e, lines=new, trap=moved(e["trap"]))
    return dict(case, engines=engines)


def failure_signature(failure):
    """Preserve the observed discrepancy while code addresses and timing move."""
    signal = failure["signal"]
    model, rtl = failure["model"], failure["rtl"]
    phase = "setup" if failure["phase_clock"] < 0 else "run"
    if signal == "pc":
        # Keep the diverging engines and relative PC error after relocation.
        detail = [(i, (b - a) % 512) for i, (a, b) in enumerate(zip(model, rtl)) if a != b]
    elif signal in {"pad_rise", "pad_fall", "pin_out", "oe", "flags", "status", "fifo_levels"}:
        mask = model ^ rtl
        detail = (mask, model & mask)  # same wrong bits, in the same direction
    else:
        detail = (model, rtl)  # preserve the actual bus or memory transaction
    return phase, signal, detail


def shrink(exe, case, failure):
    attempts = 0
    signature = failure_signature(failure)

    def same(candidate):
        nonlocal attempts
        attempts += 1
        f, _ = simulate(exe, candidate)
        return f and failure_signature(f) == signature
    # Run to a fixed point: removing later code may make earlier code removable.
    changed = True
    while changed:
        changed = False
        for i, e in enumerate(case["engines"]):
            size = len(e["lines"])
            while size:
                first = 0
                while first + size <= len(case["engines"][i]["lines"]):
                    trial = remove_lines(case, i, first, size)
                    if same(trial):
                        case = trial
                        changed = True
                    else:
                        first += 1 if size == 1 else size
                size //= 2
    return case, attempts


def asm_source(rng):
    """Exercise both successful parse paths and nearly-valid or arbitrary input."""
    sc = rng.randrange(4)
    header = f".side_set {sc}\n.define N 2\n.trap entry\n.wrap_target\nentry: "
    lines = [instruction(rng, 64, sc) for _ in range(rng.randrange(1, 10))]
    src = header + "\n".join(lines) + "\n.wrap"
    alphabet = string.printable + "λ\x00\u2003"
    mode = rng.randrange(8)
    if mode == 0:
        return "".join(rng.choices(alphabet, k=rng.randrange(100)))
    if mode == 1:
        a, b = sorted(rng.choices(range(len(src) + 1), k=2))
        return src[:a] + "".join(rng.choices(alphabet, k=rng.randrange(16))) + src[b:]
    if mode == 2:
        return rng.choice([".word", ".side_set", ".trap", ".define", "mput", "ljmp",
                           "wait", "jmp", "mov", "skip", "out"]) + " " + rng.choice(
            ["", "N", "0x", "-1", "512", "65536", "q,", "λ", "side 0 []"])
    if mode == 3:
        return src + f"\n.word {rng.getrandbits(16)}"
    if mode == 4:
        return "ljmp target\n" + "nop\n" * rng.choice([0, 62, 63, 509, 510]) + "target: nop"
    if mode == 5:
        return src.replace("entry:", "entry: entry:")
    return src


def asm_check(source):
    try:
        p = asm.assemble(source)
    except asm.AsmError:
        return "rejected", None
    except Exception as exc:
        return "crash", f"{type(exc).__name__}: {exc}"
    if len(p.code) > 512 or any(type(w) is not int or not 0 <= w < 65536 for w in p.code):
        return "invalid", "instruction width or image size"
    if not 0 <= p.trap < 512 or not 0 <= p.wrap_bottom < 512 or not -1 <= p.wrap_top < 512:
        return "invalid", "unrepresentable trap or wrap address"
    # The ISA permits reserved bits only via explicit .word escapes. Track
    # positions, including ljmp expansion, so one raw word cannot hide another.
    raw_positions = set()
    pc = 0
    for line in source.splitlines():
        body = re.split(r";|//", line, maxsplit=1)[0].strip()
        body = re.sub(r"^(?:[A-Za-z_]\w*:\s*)+", "", body)
        if body.lower().startswith(".word"):
            raw_positions.add(pc)
        elif not body or body.startswith("."):
            continue
        pc += 2 if body.split()[0].lower() == "ljmp" else 1
    try:
        lines = [asm.disassemble(w, p.side_count) for w in p.code]
        if any(line.startswith(".word") and i not in raw_positions for i, line in enumerate(lines)):
            return "invalid", "mnemonic emitted a reserved encoding"
        rebuilt = asm.assemble(f".side_set {p.side_count}\n" + "\n".join(lines))
    except Exception as exc:
        return "roundtrip", f"{type(exc).__name__}: {exc}"
    if p.code != rebuilt.code:
        return "roundtrip", "reassembled words differ"
    return "accepted", None


def reduce_source(source, signature):
    size = max(1, len(source) // 2)
    while size:
        pos = 0
        while pos + size <= len(source):
            smaller = source[:pos] + source[pos + size:]
            if asm_check(smaller) == signature:
                source = smaller
                pos = 0
            else:
                pos += 1
        size //= 2
    return source


def dump(path, data):
    scratch = path.with_suffix(".tmp")
    scratch.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
    scratch.replace(path)


def fuzz_assembler(args, counts, findings):
    def check(source):
        outcome, detail = asm_check(source)
        counts[outcome] += 1
        if detail is not None and (outcome, detail) not in findings:
            path = args.out / f"asm-{len(findings) + 1}.json"
            dump(path, dict(outcome=outcome, detail=detail, source=reduce_source(source, (outcome, detail))))
            findings.add((outcome, detail))

    rng = random.Random(f"assembler-{args.seed}")
    for _ in range(args.asm_cases):
        check(asm_source(rng))
    if args.hypothesis:
        from hypothesis import given, seed, settings, strategies as st

        @seed(args.seed)
        @settings(max_examples=args.hypothesis, database=None, deadline=None)
        @given(st.one_of(st.text(max_size=512),
                         st.integers(0, 2**64-1).map(lambda n: asm_source(random.Random(n))),
                         st.lists(st.sampled_from([".word", "jmp", "side", "0", "[", "]",
                                                   ".trap", "-1", "512", ":", ",", "\n"]),
                                  max_size=40).map(" ".join)))
        def property_test(source):
            check(source)
        property_test()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seed", type=int, default=1, help="first case seed")
    limit = ap.add_mutually_exclusive_group()
    limit.add_argument("--programs", type=int, help="number of three-engine cases (default 10)")
    limit.add_argument("--hours", type=float, help="wall time for RTL vs model, excluding build/assembler")
    ap.add_argument("--clocks", type=int, default=1024, help="run clocks per case after bring-up")
    ap.add_argument("--asm-cases", type=int, default=500, help="seeded assembler property inputs")
    ap.add_argument("--hypothesis", type=int, default=0, help="additional examples using the hypothesis package")
    ap.add_argument("--asm-only", action="store_true")
    ap.add_argument("--out", type=Path, default=Path("fuzz-results"))
    ap.add_argument("--replay", type=Path, help="rerun an RTL or assembler reproducer (fails if reproduced)")
    args = ap.parse_args()
    if (args.programs is not None and args.programs < 1 or args.hours is not None and
            not 0 < args.hours < float("inf") or args.clocks < 208 or min(args.asm_cases, args.hypothesis) < 0):
        ap.error("use positive run limits, at least 208 clocks and nonnegative assembler counts")
    repro = json.loads(args.replay.read_text()) if args.replay else None
    if repro and "source" in repro:
        outcome, detail = asm_check(repro["source"])
        print(json.dumps(dict(outcome=outcome, detail=detail)))
        return int(detail is not None)
    counts = Counter(mismatches=0)
    assembler = Counter(accepted=0, rejected=0, crash=0, invalid=0, roundtrip=0)
    findings = set()
    if not repro:
        args.out.mkdir(parents=True, exist_ok=True)
        if (args.out / "summary.json").exists():
            ap.error("output already contains a campaign; choose a fresh --out directory")
        fuzz_assembler(args, assembler, findings)
    summary = dict(seed=args.seed, clocks_per_case=args.clocks, assembler=assembler, rtl=counts)
    if args.asm_only:
        dump(args.out / "summary.json", summary)
        print(json.dumps(summary))
        return int(bool(findings))
    with tempfile.TemporaryDirectory(prefix="pemu-fuzz-") as d:
        os.environ["TMPDIR"] = d
        # Verilator's simulation SRAMs have deterministic zero power-up.
        os.environ.pop("PEMU_MEMINIT", None)
        exe = build(Path(d))
        if repro:
            failure, coverage = simulate(exe, repro["case"])
            print(json.dumps(dict(failure=failure, coverage=coverage)))
            return int(failure is not None)
        start_time = time.monotonic()
        for index in itertools.count():
            seed = args.seed + index
            case = make_case(seed, args.clocks)
            failure, coverage = simulate(exe, case)
            counts.update(coverage)
            counts["cases"] += 1
            counts["engine_programs"] += len(case["engines"])
            if failure:
                counts["mismatches"] += 1
                path = args.out / f"rtl-{seed}.json"
                dump(path, dict(case=case, failure=failure))
                reduced, attempts = shrink(exe, case, failure)
                minimized, _ = simulate(exe, reduced)
                if minimized is None or failure_signature(minimized) != failure_signature(failure):
                    raise RuntimeError("reduced case did not replay")
                dump(path, dict(case=reduced, failure=minimized, original_failure=failure,
                                original_seed=seed, shrink_attempts=attempts))
            elapsed = time.monotonic() - start_time
            done = (elapsed >= args.hours * 3600 if args.hours else index + 1 >= (args.programs or 10))
            if index % 100 == 0 or failure or done:
                summary.update(last_seed=seed, wall_seconds=round(elapsed, 3), complete=done)
                dump(args.out / "summary.json", summary)
                print(json.dumps(summary), flush=True)
            if done:
                break
    return int(bool(findings or counts["mismatches"]))


if __name__ == "__main__":
    sys.exit(main())
