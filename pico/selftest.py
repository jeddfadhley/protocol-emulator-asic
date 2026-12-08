"""Run after Basys 3 centre-button reset. All observations use the host SPI."""
from pemu_host import CHIP_ID, CTRL, PIN_OUT, Pemu

# lab/programs/branch.pasm and the engine 0 configuration from lab/session.py.
BRANCH = (0x90a0, 0x7020, 0x1025, 0xf001, 0x1007, 0xf000, 0xb042, 0xb342, 0xa042)
BRANCH_CONFIG = (3, 0x2080, 0x08aa, 0x0091, 2, 0xffff, 0, 0, 0, 0, 0)
CLKDIV, PROG, X, FIFO, PC = 0x40, 0x41, 0x49, 0x4f, 0x76


def expect(label, got, want):
    if got != want:
        raise ValueError("%s expected %r, got %r" % (label, want, got))


def branch(chip, dataset, arm=None):
    """Run one lab shot. An optional callback arms a scope after setup."""
    if dataset not in ("A", "B"):
        raise ValueError("expected dataset A or B")
    chip.stop()
    chip.write(CTRL, 1 << 8)  # flush engine 0 FIFOs
    chip.write(PIN_OUT, 0 if dataset == "A" else 1 << 10)
    chip.load(0, BRANCH)
    chip.write_burst(CLKDIV, BRANCH_CONFIG)
    chip.write(FIFO, 0xffff if dataset == "A" else 0)
    if arm:
        arm()
    chip.start(1)
    for _ in range(20):
        pc = chip.read(PC)
        if pc == 8:
            break
    expect("park PC", pc, 8)
    expect("marker/data", chip.read(PIN_OUT) & 0x500, 0x400 if dataset == "A" else 0)


def run(chip=None, board=None):
    label = "SPI identity"
    identified = False
    try:
        if chip is None:
            chip = Pemu(board=board)
        expect("ID", chip.read(CHIP_ID), 0x5045)
        expect("version", chip.read(0x6e), 5)
        identified = True
        chip.stop()
        print("PASS", label)

        label = "registers"
        chip.write(X, 0xa53c, 0x18e7)  # stopped engine 0 X and Y
        expect("X/Y", chip.read(X, 2), [0xa53c, 0x18e7])
        print("PASS", label)

        label = "IMEM execution"
        chip.load(0, (0xe037, 0xa042))  # set x, 23 / nop (wrap on nop)
        expect("write-only window", chip.read(0, 2), [0, 0])
        chip.write(PROG, 0x0410)
        chip.start(1)
        expect("X", chip.read(X), 23)
        chip.stop()
        print("PASS", label)

        label = "packet RAM"
        pattern = [0x0123, 0x4567, 0x89ab, 0xcdef]
        chip.ram_write(510, pattern)
        expect("words 510..513", chip.ram_read(510, 4), pattern)
        print("PASS", label)

        for dataset in ("A", "B"):
            label = "branch " + dataset
            branch(chip, dataset)
            print("PASS", label)
        return True
    except Exception as exc:
        print("FAIL", label, exc)
        return False
    finally:
        if identified:
            chip.stop()


if __name__ == "__main__":
    run()
