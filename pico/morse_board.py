"""Send one message with the draw-1 Morse keyer on Basys 3 LED 8 / JB1."""
from pemu_host import CHIP_ID, CTRL, Pemu


def transmit(chip, code, config, words):
    """Run on the XIAO. Engine 0 times every edge and stalls low at the end."""
    if chip.read(CHIP_ID) != 0x5045:
        raise RuntimeError("Check the XIAO SPI wiring and the Basys 3 Pico image")
    chip.stop()
    chip.write(0x78, 0)          # select the engine 0 register bank
    chip.write(CTRL, 1 << 8)     # flush stale FIFO words before preloading
    chip.write(0x67, 1 << 8)     # PIN_CLR: key up
    chip.load(0, code)
    chip.write_burst(0x40, config)
    chip.write_burst(0x4f, words[:4])
    chip.start(1)
    for word in words[4:]:
        while (chip.read(0x4d) >> 5) & 7 == 4:  # TX FIFO full
            pass
        chip.write(0x4f, word)
    while chip.read(0x4d) & 0x8e0 != 0x800:    # FIFO empty and stalled on pull
        pass


def prepare(message, clkdiv=62499):
    """On the PC, assemble the original firmware and encode its FIFO words."""
    import sys
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    from stranger.morse.attempt import CODES, PIN, encode
    from pemu.asm import assemble_file
    from pemu.host import EngineConfig, config_writes

    words = message.lower().split()
    if not words or any(ch not in CODES for word in words for ch in word):
        raise ValueError("Supply a Morse message using letters, digits or .,:?-/()=+@")
    data = [encode(ch, i == len(word) - 1, j == len(words) - 1)
            for j, word in enumerate(words) for i, ch in enumerate(word)]
    program = assemble_file(root / "stranger/morse/morse_tx.pasm")
    cfg = EngineConfig(clkdiv=clkdiv, set_base=PIN, set_count=1, out_base=PIN)
    return program.code, [v for _, v in config_writes(0, program, 0, cfg)], data


if __name__ == "__main__":
    import argparse
    import subprocess
    from pathlib import Path
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("message")
    parser.add_argument("--port", default="auto", help="XIAO MicroPython USB port")
    args = parser.parse_args()
    try:
        payload = prepare(args.message)
    except ValueError as exc:
        parser.error(str(exc))
    command = "from morse_board import Pemu, transmit\ntransmit(Pemu(board='xiao'), %r, %r, %r)" % payload
    subprocess.run(["mpremote", "connect", args.port, "mount", str(Path(__file__).parent.resolve()),
                    "exec", command], check=True)
