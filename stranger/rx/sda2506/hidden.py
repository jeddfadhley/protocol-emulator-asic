"""Receive-round hidden test for sda2506 (Siemens SDA 2506-5 1-Kbit serial EEPROM).

The chip is a bus monitor on the 3-wire bus between a controller and an
SDA 2506-5: it sees CLK, DATA and CE# and reports every command (read,
write, erase) with its address and data byte. For a read the data byte is
the one the memory drives on DATA (the normal reply, as a monitor sees it).

Wire format (SDA 2506-5 data sheet, "Functional description" / "Serial
interface" and its timing diagrams; see NOTES.md):
  - idle: CE# high, CLK low, DATA high (released, pull-up).
  - with CE# high, the controller shifts bits in on the rising CLK edge,
    LSB first: write = D0..D7, A0..A6, C (16 bits); read and erase = A0..A6,
    C (8 bits). C = 0 read, C = 1 program.
  - CE# falls: execute. For C = 1 the DATA level at the falling CE# edge
    selects write (0) or erase (1); CE# stays low for the programming time,
    then rises. For C = 0 the memory puts D0..D7 on DATA, one bit per CLK
    pulse (driven after the rising edge, valid at the falling edge), then
    CE# rises.
"""

DECODER = "sda2506"
CHANNELS = {"clk": 16, "d": 17, "ce": 18}     # ui_in[0], ui_in[1], ui_in[2]
OPTIONS = {}
STACK = ()
ANNOTATION = "databyte"      # address, control bit, write data and read data
SAMPLERATE = 50e6
TAIL_CLOCKS = 10_000

N_MESSAGES = 12

CLK_B, D_B, CE_B = 1 << 16, 1 << 17, 1 << 18
US = 50                      # clocks per microsecond at 50 MHz

# Timing ranges, in microseconds (NOTES.md: where each comes from).
T_HIGH = (5.0, 20.0)         # CLK high time, per pulse
T_LOW = (5.0, 20.0)          # CLK low time, per pulse (also CE#-to-CLK and CLK-to-CE#)
T_SETUP = 1.0                # DATA stable at least this long before the rising CLK edge
T_HOLD = 1.0                 # DATA held at least this long after the falling CLK edge
T_OUT = (0.5, 2.0)           # memory's DATA output delay after the rising CLK edge (read)
T_GAP = (5.0, 100.0)         # CE# high (bus idle) between one command and the next
T_PROG = (5000.0, 10000.0)   # CE# low for a write or erase (programming time)


def messages(rng):
    """12 commands: at least 3 of each kind, addresses 0x00 and 0x7F, data
    0x00, 0xFF, 0x55 / 0xAA among them, the rest random; random order."""
    ops = ["read"] * 3 + ["write"] * 3 + ["erase"] * 3
    ops += [rng.choice(["read", "write", "erase"]) for _ in range(N_MESSAGES - len(ops))]
    rng.shuffle(ops)
    addrs = [0x00, 0x7F] + [rng.randrange(128) for _ in range(N_MESSAGES - 2)]
    rng.shuffle(addrs)
    datas = [0x00, 0xFF, rng.choice([0x55, 0xAA]), 0x01, 0x80]
    datas += [rng.randrange(256) for _ in range(N_MESSAGES - len(datas))]
    rng.shuffle(datas)
    # make sure the extreme data values land on commands that carry data
    with_data = [i for i, op in enumerate(ops) if op != "erase"]
    extreme = [0x00, 0xFF, 0x55 if 0x55 in datas else 0xAA]
    for k, i in enumerate(with_data[:3]):
        datas[i] = extreme[k]
    out = []
    for op, a, d in zip(ops, addrs, datas):
        m = {"op": op, "addr": a}
        if op != "erase":
            m["data"] = d
        out.append(m)
    return out


def payload_bits(msg):
    """Control bit C (1) + write/erase selector for C = 1 (1) + address (7)
    + data byte (8) where the command carries one."""
    return {"read": 1 + 7 + 8, "write": 1 + 1 + 7 + 8, "erase": 1 + 1 + 7}[msg["op"]]


def expected(msgs):
    out = []
    for m in msgs:
        a = m["addr"]
        if m["op"] == "write":
            out += ["data: %02X" % m["data"], "addr: %02X" % a, "CB: 01"]
        elif m["op"] == "erase":
            out += ["addr: %02X" % a, "CB: 01"]
        else:
            out += ["addr: %02X" % a, "read: %02X" % a, "CB: 00", "%02X" % m["data"]]
    return out


CORNERS = ["fast", "slow"]


def stimulus(msgs, rng, corner=None):
    def pick(rng_range, fast_is_low=True):
        lo, hi = rng_range
        if corner == "fast":
            return lo if fast_is_low else hi
        if corner == "slow":
            return hi if fast_is_low else lo
        return rng.uniform(lo, hi)

    def clocks(us):
        return max(1, int(round(us * US)))

    sig = []
    state = {"clk": 0, "d": 1, "ce": 1}

    def val():
        return (CLK_B if state["clk"] else 0) | (D_B if state["d"] else 0) | \
               (CE_B if state["ce"] else 0)

    def hold(n):
        sig.extend([val()] * n)

    def low_phase_with_data(bit):
        """A CLK low phase in which DATA changes to `bit`: at least T_HOLD after
        the falling edge, at least T_SETUP before the next rising edge.
        fast: data changes as late as allowed; slow: as early as allowed."""
        n = clocks(pick(T_LOW))
        first, last = clocks(T_HOLD), n - clocks(T_SETUP)
        if corner == "fast":
            at = last
        elif corner == "slow":
            at = first
        else:
            at = rng.randint(first, last)
        hold(at)
        state["d"] = bit
        hold(n - at)

    def pulse_in():
        state["clk"] = 1
        hold(clocks(pick(T_HIGH)))
        state["clk"] = 0

    hold(1000)
    for m in msgs:
        a = m["addr"]
        bits = []
        if m["op"] == "write":
            bits += [(m["data"] >> i) & 1 for i in range(8)]
        bits += [(a >> i) & 1 for i in range(7)]
        bits.append(0 if m["op"] == "read" else 1)
        # bus idle (CE# high, CLK low) between commands: DATA settles to the first bit
        n = clocks(pick(T_GAP))
        hold(clocks(T_HOLD))
        state["d"] = bits[0]
        hold(max(clocks(T_SETUP), n - clocks(T_HOLD)))
        for k, b in enumerate(bits):
            if k:
                low_phase_with_data(b)
            pulse_in()
        # last low phase before CE# falls: DATA = selector (write 0 / erase 1)
        # or released (high) for a read
        sel = {"write": 0, "erase": 1, "read": 1}[m["op"]]
        low_phase_with_data(sel)
        state["ce"] = 0
        if m["op"] == "read":
            d = m["data"]
            for i in range(8):
                hold(clocks(pick(T_LOW)))
                state["clk"] = 1
                th = clocks(pick(T_HIGH))
                tout = clocks(pick(T_OUT, fast_is_low=False))
                hold(tout)
                state["d"] = (d >> i) & 1
                hold(th - tout)
                state["clk"] = 0
            hold(clocks(pick(T_LOW)))
            state["ce"] = 1
            hold(clocks(T_HOLD))
            state["d"] = 1            # memory releases DATA
        else:
            hold(clocks(pick(T_PROG)))
            state["ce"] = 1
            hold(clocks(T_HOLD))
            state["d"] = 1            # controller releases DATA
    hold(clocks(pick(T_GAP)))
    return sig
