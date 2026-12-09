"""Clock-dependent parts of the 10BASE-T firmware. CLKDIV is zero."""
from pathlib import Path

from .asm import assemble, assemble_file

PROGRAMS = Path(__file__).resolve().parents[1] / "programs"


def program(name, core_hz=50_000_000):
    trigger_tx = name == "eth_tx_trigger"
    if trigger_tx:
        name = "eth_tx"
    path = PROGRAMS / (name + ".pasm")
    parameters = {}
    if name == "eth_rx_line":
        # Its data loop follows the line helper's recovered clock.
        return assemble_file(path)
    if core_hz == 60_000_000:
        if name in ("eth_tx", "eth_tx_fcs"):
            path = PROGRAMS / "60mhz" / path.name
            if trigger_tx:
                parameters["IDLE_ENTRY"] = 1  # prime instead of idle
        else:
            parameters = {"HUNT_DELAY": 2, "DATA_DELAY": 1}
            if name == "eth_trigger":
                parameters["GAP_DELAY"] = 17
                parameters["ARM_TX"] = assemble("set flag, 7").code[0]
    elif core_hz != 50_000_000:
        raise ValueError(f"No {name} timing for {core_hz} Hz")
    return assemble_file(path, parameters=parameters)


def bitinc(core_hz):
    return round(65536 * 10_000_000 / core_hz)


def nlp_divider(core_hz):
    # With a 16-bit timeout of 0xffff, choose the nearest period to 16 ms.
    return round(0.016 * core_hz / 65537) - 1
