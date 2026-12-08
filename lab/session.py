"""Shared program images, input words and register writes for the bench and RTL."""
import argparse
import sys
from pathlib import Path

LAB = Path(__file__).resolve().parent
sys.path.insert(0, str(LAB.parent / "sw"))

from pemu.asm import assemble_file
from pemu.host import EngineConfig, setup_writes, start_writes
from pemu.model import A_DMA0, A_PIN_OUT, A_RAM_ADDR, A_RAM_DATA, R_FIFO, dma_word, engine_base

CASES = ("uart", "spi", "manchester", "branch", "dual", "dma")
PINS = {8: "JB1", 9: "JB2", 10: "JB3"}


def engines(case, dataset):
    """Yield (program, mapping, input words), in engine number order."""
    program = assemble_file(LAB / "programs" / f"{case}.pasm")
    for engine in range(2 if case == "dual" else 1):
        pin = 9 if engine else 10
        cfg = EngineConfig(clkdiv=3, out_base=pin, set_base=pin, set_count=1,
                           side_base=15 if engine else 8, out_right=True)
        if case == "dma":
            words = [0x11, 0x42, 0x20, 0x87, 0x39, 0x10]
        elif case == "branch":
            words = [0xffff]
        else:
            words = [0xac if engine else 0x53]
        if dataset == "B":
            words = [w ^ (0xffff if case in ("branch", "dma") else 0xff) for w in words]
        yield program, cfg, words


def idle(case, dataset):
    # Paired streams start with complementary data levels. UART idles high.
    if case == "uart":
        return 1 << 10
    if case == "dual" and dataset == "A":
        return 1 << 9
    return (1 << 10) if dataset == "B" else 0


def registers(case, dataset):
    setup = [(A_PIN_OUT, idle(case, dataset))]
    mask = 0
    for engine, (program, cfg, words) in enumerate(engines(case, dataset)):
        mask |= 1 << engine
        setup += setup_writes(engine, program, 0, cfg)
        if case == "dma":
            setup += [(A_RAM_ADDR, 0), *((A_RAM_DATA, w) for w in words),
                      (A_DMA0, dma_word(0, len(words), False))]
        else:
            setup += [(engine_base(engine) + R_FIFO, w) for w in words]
    return setup, start_writes(mask)


def main():
    ap = argparse.ArgumentParser(description="Load one shot over the Basys 3 USB bridge")
    ap.add_argument("case", choices=CASES)
    ap.add_argument("dataset", choices=("A", "B"))
    ap.add_argument("--port", help="serial port (default: auto-detect)")
    ap.add_argument("--chip-script", type=int, choices=(50, 60), metavar="MHz",
                    help="print this shot as a Tiny Tapeout MicroPython script")
    args = ap.parse_args()
    setup, start = registers(args.case, args.dataset)
    if args.chip_script:
        print("from pemu_board import Pemu, TTBoardSpi")
        print(f"chip = Pemu(TTBoardSpi(clock_hz={args.chip_script * 1_000_000}))")
        print("chip.check()")
        print(f"for addr, value in {setup!r}:\n    chip.write(addr, value)")
        print("input('Arm on D0 rising, then press Enter. ')")
        print(f"for addr, value in {start!r}:\n    chip.write(addr, value)")
        return
    from pemu.fpga import SerialLink, pemu_board

    link = SerialLink(port=args.port)
    try:
        link.reset()
        chip = pemu_board.Pemu(link)
        chip.check()
        if link.clock_hz() != 50_000_000:
            ap.error("the lab bitstream must report a 50 MHz PEMU clock")
        for addr, value in setup:
            chip.write(addr, value)
        chip.check()  # drain posted setup writes before arming the instrument
        input(f"{args.case}-{args.dataset} ready. Arm single shot on JB1 rising, then press Enter. ")
        for addr, value in start:
            chip.write(addr, value)
        link.identify()  # collect the start acknowledgement before disconnecting
    finally:
        link.close()


if __name__ == "__main__":
    main()
