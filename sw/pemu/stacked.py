"""Stacked sigrok decoders: device-level checks of the shipped base programs.

sigrok's device decoders (an SPI flash, an SD card, an I2C RTC, Modbus,
an STM32's JTAG chain, a 1-Wire thermometer, ...) sit on top of a bus
decoder (spi, i2c, uart, jtag, onewire_link > onewire_network) and read
whole device transactions. Each check here

  1. runs an UNCHANGED shipped program (spi_master, i2c_master, uart_tx,
     jtag, onewire) on the cycle-exact model, with the host sending a real
     command sequence from the device's datasheet (no new firmware);
  2. attaches a small device model that answers where the device decoder
     reads data back (flash ID and data, SD card R1/R7/data block, RTC
     registers, ...);
  3. decodes the pins with sigrok's bus decoder and the device decoder
     stacked on it, and asserts that the device decoder's annotations equal
     the transactions we meant (the values come from the datasheets and the
     command sequence, not from sigrok's output), with no warnings.

What this shows and what it does not: the chip's part is still the base
protocol (bit timing, framing, chip select, ACK, TCK/TMS/TDI), which the
26 protocol checks in pemu.independent already cover. The stacked decoders
add that whole device transactions, as a real driver sends them, come out
of the shipped programs intact and in a form an independent device-level
decoder accepts. The device models are ours. These checks are reported in
their own column ("stacked decoders: N/12") and are not protocols: they are
never added to the protocol count.

    cd sw && python3 -m pemu.independent --timing stacked
"""

from . import independent as ind
from . import scenarios as sc
from . import scenarios_ext as ext
from . import sigrok
from .model import A_PIN_CLR, A_PIN_OE, A_PIN_SET
from .more import jtag as m_jtag
from .periph import I2cTarget, SpiSlave, UartSource, bit
from .periph_ext import OneWireDevice, crc8_maxim

CLOCK = ind.CLOCK
U = sigrok.Trace.ui

# Warning/error annotation classes of the stacked decoders used here (on
# top of pemu.independent.PROBLEMS, which covers the bus decoders).
STACKED_PROBLEMS = ind.PROBLEMS | {
    "bit-warning",                                  # sdcard_spi
    "cs-error", "sc-error", "error-indication",     # modbus
}


def no_problems(results):
    bad = [(ss, dec, d[0], d[1][0]) for ss, es, dec, kind, d in results
           if kind == "ann" and d[0] in STACKED_PROBLEMS]
    assert not bad, f"sigrok complained: {bad[:5]}"


def texts(results, decoder, names=None):
    """Texts of `decoder`'s annotations (only classes in `names`, if given)."""
    if names is None:
        return sigrok.texts(results, decoder=decoder)
    return [t for *_, t in ind.anns(results, names, decoder)]


# ----- SPI: host side and a generic device -----

class SpiDev(SpiSlave):
    """SPI mode 0 device whose MISO bytes come from `reply(frame)`: frame is
    the list of MOSI bytes received since chip select fell. `end(frame)` runs
    when chip select rises (where a real device acts on the command)."""

    def __init__(self, reply=lambda frame: 0xFF, end=None, miso=sc.MISO):
        self.reply_fn, self.end_fn = reply, end
        self.frame_start, self.prev_cs = 0, 1
        self.frames = []
        super().__init__(sc.SCK, sc.MOSI, miso, sc.CS)

    def _next(self):
        return self.reply_fn(self.received[self.frame_start:]) & 0xFF

    def step(self, wires):
        cs = bit(wires, sc.CS)
        if cs == 0 and self.prev_cs == 1:
            self.frame_start, self.nbits = len(self.received), 0
            self.tx = self._next()
            self.out = (self.tx >> 7) & 1
        elif cs == 1 and self.prev_cs == 0:
            frame = self.received[self.frame_start:]
            self.frames.append(frame)
            if self.end_fn:
                self.end_fn(frame)
        self.prev_cs = cs
        return super().step(wires)


async def spi_setup(b, dev, extra_oe=0, clkdiv=3):
    b.gpio(dev)
    await b.setup(0, sc.program("spi_master"), 0, sc.spi_cfg(clkdiv))
    await b.write(A_PIN_SET, 1 << sc.CS)
    await b.write(A_PIN_OE, (1 << sc.SCK) | (1 << sc.MOSI) | (1 << sc.CS) | extra_oe)
    await b.start(1)


async def spi_frame(b, data):
    """One chip-select frame: CS low, the bytes (at most 4 in flight, so
    the RX FIFO never fills), CS high. Returns the MISO bytes."""
    await b.write(A_PIN_CLR, 1 << sc.CS)
    got = []
    for i in range(0, len(data), 4):
        chunk = data[i:i + 4]
        await b.send(0, [x << 8 for x in chunk])
        got += await b.drain(0, len(chunk))
    await b.run(8)
    await b.write(A_PIN_SET, 1 << sc.CS)
    await b.run(16)
    return got


def spi_decode(tr, pd, opts=None, miso=True, mosi=True):
    ch = {"clk": sc.SCK, "cs": sc.CS}
    if mosi:
        ch["mosi"] = sc.MOSI
    if miso:
        ch["miso"] = sc.MISO
    return sigrok.decode("spi", tr, ch, CLOCK, {"cpol": 0, "cpha": 0},
                         stack=[(pd, opts or {})])


def record(scenario, after=0):
    """pemu.independent.record, through the module (so sigrok_cli's
    recorder sees the calls)."""
    return ind.record(scenario, after)


# ----- 1. SPI NOR flash (spiflash): Macronix MX25L1605D -----

class Mx25l1605d:
    """MX25L1605D (16 Mbit) datasheet: RDID 0x9F -> C2 20 15, REMS 0x90 ->
    C2 14, RDSR 0x05 (WIP bit 0, WEL bit 1), WREN 0x06, PP 0x02, READ 0x03.
    A page program leaves the part busy (WIP) for one status poll."""
    JEDEC = [0xC2, 0x20, 0x15]
    REMS = [0xC2, 0x14]

    def __init__(self):
        self.mem = bytearray([0xFF]) * (1 << 21)
        self.wel, self.busy = 0, False

    def reply(self, f):
        if not f:
            return 0xFF
        cmd, n = f[0], len(f)
        if cmd == 0x9F and n <= 3:
            return self.JEDEC[n - 1]
        if cmd == 0x90 and 4 <= n <= 5:
            return self.REMS[n - 4]
        if cmd == 0x05:
            return (0x03 if self.busy and n == 1 else 0x00) | (self.wel << 1)
        if cmd == 0x03 and n >= 4:
            addr = f[1] << 16 | f[2] << 8 | f[3]
            return self.mem[(addr + n - 4) % len(self.mem)]
        return 0xFF

    def end(self, f):
        if f == [0x06]:
            self.wel = 1
        elif f and f[0] == 0x02 and self.wel and len(f) > 4:
            addr = f[1] << 16 | f[2] << 8 | f[3]
            for k, d in enumerate(f[4:]):      # within the 256-byte page
                a = (addr & ~0xFF) | ((addr + k) & 0xFF)
                self.mem[a] &= d
            self.wel, self.busy = 0, True
        elif f and f[0] == 0x05:
            self.busy = False


FLASH_ADDR, FLASH_DATA = 0x001000, list(b"PEMU-SPI")


async def spiflash_scenario(b):
    flash = Mx25l1605d()
    await spi_setup(b, SpiDev(flash.reply, flash.end))
    assert await spi_frame(b, [0x9F, 0, 0, 0]) == [0xFF] + flash.JEDEC       # RDID
    assert await spi_frame(b, [0x90, 0, 0, 0, 0, 0]) == [0xFF] * 4 + flash.REMS   # REMS
    await spi_frame(b, [0x06])                                                # WREN
    a = FLASH_ADDR.to_bytes(3, "big")
    await spi_frame(b, [0x02, *a] + FLASH_DATA)                               # PP
    assert await spi_frame(b, [0x05, 0, 0]) == [0xFF, 0x03, 0x00]             # RDSR: busy, done
    got = await spi_frame(b, [0x03, *a] + [0] * len(FLASH_DATA))              # READ
    assert got[4:] == FLASH_DATA, got


def check_spiflash():
    r = spi_decode(record(spiflash_scenario), "spiflash", {"chip": "macronix_mx25l1605d"})
    # (RDID's own line names the part from the JEDEC capacity byte with a
    # table keyed by REMS IDs, so it says MX25L3205D for 0x15; its fields
    # are checked below instead, and REMS names the part.)
    cmds = texts(r, "spiflash", {"rems", "wren", "pp", "rdsr", "read"})
    data = " ".join("%02x" % x for x in FLASH_DATA)
    ind.expect(cmds, [
        "Read electronic manufacturer & device ID (REMS): Device = Macronix MX25L1605D",
        "Command: Write enable (WREN)",
        "Page program (addr 0x001000, 8 bytes): " + data,
        "Command: Read status register (RDSR)", "Command: Read status register (RDSR)",
        "Read data (addr 0x001000, 8 bytes): " + data,
    ], "spiflash commands")
    fields = [t for t in texts(r, "spiflash", "field")
              if t.startswith(("Manufacturer ID", "Memory type", "Device ID"))]
    ind.expect(fields, ["Manufacturer ID: 0xc2", "Memory type: 0x20", "Device ID: 0x15",
                        "Manufacturer ID: 0xc2", "Device ID: 0x14"], "spiflash IDs")
    no_problems(r)
    return "RDID C2 20 15, REMS -> MX25L1605D, WREN, PP 8 bytes, RDSR busy/done, READ back"


# ----- 2. SD card in SPI mode (sdcard_spi) -----

def crc16_ccitt(data):
    """CRC-16/XMODEM (x^16 + x^12 + x^5 + 1), the SD data-block CRC."""
    crc = 0
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) if crc & 0x8000 else crc << 1
            crc &= 0xFFFF
    return crc


def sd_command(index, arg):
    body = [0x40 | index] + list(arg.to_bytes(4, "big"))
    return body + [sc.crc7(body) << 1 | 1]


SD_BLOCK = bytes((7 * k + 1) & 0xFF for k in range(512))
SD_LBA = 0x2000


class SdCardSpi:
    """An SDHC card in SPI mode (SD Physical Layer Simplified Spec. 7.2/7.3):
    one R1 byte after one N_CR byte of 0xFF; CMD8 answers R7, CMD58 R3;
    ACMD41 answers 'idle' once, then 'ready'; CMD17 returns R1, a gap, the
    0xFE start token, 512 data bytes and the CRC16."""

    def __init__(self):
        self.ready = False          # ACMD41 has answered 0x00 (initialisation done)
        self.acmd41 = 0

    def response(self, cmd):
        idx, arg = cmd[0] & 0x3F, int.from_bytes(bytes(cmd[1:5]), "big")
        if idx == 0:
            return [0x01]
        if idx == 8:
            return [0x01, 0x00, 0x00, arg >> 8 & 0x0F, arg & 0xFF]      # R7 echoes the pattern
        if idx == 55:
            return [0x00 if self.ready else 0x01]
        if idx == 41:
            return [0x00 if self.acmd41 >= 1 else 0x01]                 # busy once, then ready
        if idx == 58:
            return [0x00, 0xC0, 0xFF, 0x80, 0x00]                      # R3: OCR, CCS = 1 (SDHC)
        if idx == 17:
            crc = crc16_ccitt(SD_BLOCK)
            return [0x00, 0xFF, 0xFE] + list(SD_BLOCK) + [crc >> 8, crc & 0xFF]
        return [0x04]                                                   # illegal command

    def reply(self, f):
        if len(f) < 6 or (f[0] & 0xC0) != 0x40:
            return 0xFF
        resp = [0xFF] + self.response(f[:6])         # N_CR = 1 byte
        k = len(f) - 6
        return resp[k] if k < len(resp) else 0xFF

    def end(self, f):
        if len(f) >= 6 and f[0] & 0x3F == 41:
            self.ready = self.response(f[:6])[0] == 0x00
            self.acmd41 += 1


async def sd_scenario(b):
    card = SdCardSpi()
    await spi_setup(b, SpiDev(card.reply, card.end))
    # power-up: at least 74 clocks with CS high and MOSI high
    await b.send(0, [0xFF << 8] * 4)
    await b.drain(0, 4)
    await b.send(0, [0xFF << 8] * 6)
    await b.drain(0, 6)

    async def cmd(index, arg, n):
        got = await spi_frame(b, sd_command(index, arg) + [0xFF] * n)
        return got[6:]
    assert (await cmd(0, 0, 2))[1] == 0x01                       # GO_IDLE_STATE
    assert (await cmd(8, 0x1AA, 6))[1:6] == [0x01, 0, 0, 0x01, 0xAA]   # SEND_IF_COND
    for want in (0x01, 0x00):                                    # APP_CMD + SD_SEND_OP_COND (HCS)
        await cmd(55, 0, 2)
        assert (await cmd(41, 0x40000000, 2))[1] == want
    assert (await cmd(58, 0, 6))[1:6] == [0x00, 0xC0, 0xFF, 0x80, 0x00]   # READ_OCR
    got = await cmd(17, SD_LBA, 1 + 1 + 2 + 512 + 2)              # READ_SINGLE_BLOCK
    assert got[3] == 0xFE and bytes(got[4:516]) == SD_BLOCK
    assert got[516] << 8 | got[517] == crc16_ccitt(SD_BLOCK)


def check_sdcard_spi():
    r = spi_decode(record(sd_scenario), "sdcard_spi")
    classes = {"cmd0", "cmd8", "cmd55", "acmd41", "cmd58", "cmd17", "r1"}
    got = texts(r, "sdcard_spi", classes)

    def hexcmd(i, arg):
        return "CMD%d: " % i + " ".join("%02x" % x for x in sd_command(i, arg))
    acmd = ["CMD55 (APP_CMD): Next command is an application-specific command",
            "ACMD41 (SD_SEND_OP_COND): Send HCS info and activate the card init process"]
    want = (["CMD0 (GO_IDLE_STATE): Reset the SD card", "R1: 0x01",
             hexcmd(8, 0x1AA), "R1: 0x01"] +
            [acmd[0], "R1: 0x01", acmd[1], "R1: 0x01", acmd[0], "R1: 0x01", acmd[1], "R1: 0x00"] +
            [hexcmd(58, 0), "R1: 0x00",
             "CMD17 (READ_SINGLE_BLOCK): Read a block from address 0x%04x" % SD_LBA, "R1: 0x00",
             "Start Block", "Block data: %s" % list(SD_BLOCK), "CRC"])
    ind.expect(got, want, "sdcard_spi")
    no_problems(r)
    return "CMD0, CMD8 (R7 1AA), CMD55+ACMD41 x2 (idle, ready), CMD58 (SDHC), CMD17 512-byte block + CRC16"


# ----- 3. LED display driver (max72xx): MAX7219 -----

MAX7219_INIT = [(0x0F, 0x00), (0x0C, 0x01), (0x0B, 0x07), (0x09, 0xFF), (0x0A, 0x08)]
MAX7219_DIGITS = [(d, d) for d in range(1, 9)]          # code B: digit k shows k


async def max7219_scenario(b):
    dev = SpiDev(miso=None)
    await spi_setup(b, dev)
    for reg, val in MAX7219_INIT + MAX7219_DIGITS:      # one 16-bit word per LOAD (CS) pulse
        await spi_frame(b, [reg, val])
    assert dev.frames == [[r, v] for r, v in MAX7219_INIT + MAX7219_DIGITS]


def check_max72xx():
    r = spi_decode(record(max7219_scenario), "max72xx", miso=False)
    got = texts(r, "max72xx", {"register", "digit"})
    want = ["Display test: off", "Shutdown: off", "Scan limit: 8", "Decode: 0b11111111",
            "Intensity: 8"] + ["Digit %d: %02X" % (d, d) for d in range(1, 9)]
    ind.expect(got, want, "max72xx")
    no_problems(r)
    return "test off, normal operation, scan 8 digits, code B, intensity 8, digits 1-8"


# ----- 4. 20-bit ADC (ltc242x): LTC2421 -----

LTC_VREF = 5.0
LTC_READS = [(0, 0x40000), (1, 0xC0000), (0, 0x00001)]   # (channel, 20-bit code)


def ltc2421_word(ch, code):
    """LTC2421 output word: bit 23 /EOC (0: ready), 22 CH, 21 SIG (1: positive),
    20 EXR, 19-0 the result, MSB first."""
    return ch << 22 | 1 << 21 | code


async def ltc2421_scenario(b):
    words = [ltc2421_word(ch, code) for ch, code in LTC_READS]
    state = {"k": 0}

    def reply(f):
        w = words[state["k"] % len(words)]
        return (w >> (16 - 8 * len(f))) & 0xFF if len(f) < 3 else 0xFF

    def end(f):
        state["k"] += 1

    await spi_setup(b, SpiDev(reply, end))
    for w in words:
        got = await spi_frame(b, [0, 0, 0])
        assert got == list(w.to_bytes(3, "big")), got


def check_ltc242x():
    r = spi_decode(record(ltc2421_scenario), "ltc242x", {"vref": LTC_VREF}, mosi=False)
    got = []
    for ss, es, name, text in ind.anns(r, {"ch0_voltage", "ch1_voltage"}, "ltc242x"):
        got.append((int(name[2]), float(text.rstrip("V"))))
    assert [c for c, _ in got] == [c for c, _ in LTC_READS], got
    lsb = LTC_VREF / 2 ** 20
    for (ch, v), (_, code) in zip(got, LTC_READS):
        want = code / 2 ** 20 * LTC_VREF                # datasheet: VIN = code / 2^20 * VREF
        assert abs(v - want) <= lsb, f"CH{ch}: sigrok {v} V, datasheet {want} V"
    no_problems(r)
    return "CH0 1.25 V, CH1 3.75 V, CH0 1 LSB (within 1 LSB of the datasheet formula)"


# ----- 5. 2.4 GHz radio (nrf24l01): nRF24L01+ -----

NRF_CE = 6           # uio[6], a GPIO


class Nrf24l01:
    """nRF24L01+ product spec. 8: every command returns STATUS on the first
    MISO byte; R_REGISTER 000A AAAA, W_REGISTER 001A AAAA (multi-byte
    registers LSByte first), W_TX_PAYLOAD 0xA0, NOP 0xFF. A CE pulse of
    >= 10 us in PTX mode sends the payload; TX_DS (STATUS bit 5) is set,
    cleared by writing 1 to it."""

    def __init__(self):
        self.regs = {0x00: [0x08], 0x05: [0x02], 0x07: [0x0E],
                     0x10: [0xE7] * 5, 0x0A: [0xE7] * 5}
        self.tx_fifo, self.ce_high, self.prev_ce = [], 0, 0

    @property
    def status(self):
        return self.regs[0x07][0]

    def reply(self, f):
        if not f:
            return self.status
        cmd = f[0]
        if cmd & 0xE0 == 0x00:
            reg = self.regs.get(cmd & 0x1F, [0])
            return reg[len(f) - 1] if len(f) - 1 < len(reg) else 0x00
        return 0x00

    def end(self, f):
        if not f:
            return
        cmd = f[0]
        if cmd & 0xE0 == 0x20 and len(f) > 1:
            reg = cmd & 0x1F
            if reg == 0x07:                                  # write 1 to clear
                self.regs[0x07] = [self.status & ~(f[1] & 0x70)]
            else:
                self.regs[reg] = list(f[1:])
        elif cmd == 0xA0:
            self.tx_fifo.append(list(f[1:]))

    def step(self, wires):
        ce = bit(wires, NRF_CE)
        self.ce_high = self.ce_high + 1 if ce else 0
        if not ce and self.prev_ce and self.tx_fifo and self.regs[0x00][0] & 0x03 == 0x02:
            self.sent = self.tx_fifo.pop(0)                  # PWR_UP, PTX: transmitted
            self.regs[0x07] = [self.status | 0x20]           # TX_DS
        self.prev_ce = ce
        return 0


NRF_ADDR = 0x123456789A
NRF_PAYLOAD = list(b"PEMU nRF24")


async def nrf_scenario(b):
    radio = Nrf24l01()
    dev = SpiDev(radio.reply, radio.end)
    b.gpio(radio)
    await spi_setup(b, dev, extra_oe=1 << NRF_CE)
    await b.write(A_PIN_CLR, 1 << NRF_CE)
    await spi_frame(b, [0x20, 0x0E])                              # CONFIG: PWR_UP, CRC 2 bytes, PTX
    await spi_frame(b, [0x25, 0x4C])                              # RF_CH 76
    await spi_frame(b, [0x30] + list(NRF_ADDR.to_bytes(5, "little")))   # TX_ADDR
    assert await spi_frame(b, [0x00, 0xFF]) == [0x0E, 0x0E]       # read CONFIG back
    await spi_frame(b, [0xA0] + NRF_PAYLOAD)                      # W_TX_PAYLOAD
    await b.write(A_PIN_SET, 1 << NRF_CE)                         # CE pulse > 10 us
    await b.run(600)
    await b.write(A_PIN_CLR, 1 << NRF_CE)
    await b.run(8)
    assert await spi_frame(b, [0xFF]) == [0x2E]                   # NOP: STATUS has TX_DS
    await spi_frame(b, [0x27, 0x20])                              # clear TX_DS
    assert radio.sent == NRF_PAYLOAD and radio.status == 0x0E


def check_nrf24l01():
    r = spi_decode(record(nrf_scenario), "nrf24l01")
    got = texts(r, "nrf24l01", {"cmd", "tx-data", "register"})
    st = 'Reg STATUS = "%02X"'
    want = [st % 0x0E, 'Cmd W_REGISTER: CONFIG = "0E"',
            st % 0x0E, 'Cmd W_REGISTER: RF_CH = "4C"',
            st % 0x0E, 'Cmd W_REGISTER: TX_ADDR = "%010X"' % NRF_ADDR,
            'Cmd R_REGISTER "CONFIG"', st % 0x0E, 'Reg CONFIG = "0E"',
            "Cmd W_TX_PAYLOAD", st % 0x0E, 'TX payload = "%s"' % bytes(NRF_PAYLOAD).decode(),
            "Cmd NOP", st % 0x2E,
            st % 0x2E, 'Cmd W_REGISTER: STATUS = "20"']
    ind.expect(sorted(got), sorted(want), "nrf24l01 annotations")
    no_problems(r)
    return "CONFIG 0E, RF_CH 76, TX_ADDR 123456789A, payload 'PEMU nRF24', CE pulse, TX_DS seen and cleared"


# ----- I2C: host side -----

async def i2c_setup(b, *devs):
    for d in devs:
        b.gpio(d)
    await b.setup(0, sc.program("i2c_master"), 0, sc.i2c_cfg())
    await b.start(1)


async def i2c_xfer(b, addr, write=(), read=0):
    """START, addr+W and `write` bytes; then (if read) a repeated START,
    addr+R and `read` bytes, the last NAKed; STOP. With no write bytes and a
    read, a plain read (START addr+R ...). Returns the bytes read."""
    words = []
    if write or not read:
        words = [sc.i2c_word(addr << 1, start=True)] + [sc.i2c_word(x) for x in write]
    if read:
        words += [sc.i2c_word(addr << 1 | 1, start=True)]
        words += [sc.i2c_word(ack=True)] * (read - 1) + [sc.i2c_word(ack=False)]
    words[-1] |= sc.i2c_word(0, stop=True) & 0x20
    res = []
    for i in range(0, len(words), 4):
        await b.send(0, words[i:i + 4])
        res += await b.drain(0, len(words[i:i + 4]))
    await b.run(300)                        # the STOP follows the last push
    acks = [r & 1 for r in res[:len(res) - read]]
    assert acks == [0] * len(acks), f"NAK from 0x{addr:02X}: {acks}"
    return [r >> 1 for r in res[len(res) - read:]] if read else []


def i2c_decode(tr, pd, opts=None):
    return sigrok.decode("i2c", tr, {"scl": sc.SCL, "sda": sc.SDA}, CLOCK, {},
                         stack=[(pd, opts or {})])


# ----- 6. EEPROM (eeprom24xx): ST M24C32 -----

class M24c32(I2cTarget):
    """M24C32 (32 Kbit, 32-byte pages): two address bytes (MSB first),
    page write wraps inside the page, reads roll over the whole array."""

    def __init__(self, address=0x50):
        super().__init__(sc.SDA, sc.SCL, address=address, size=4096)
        self.mem = [0xFF] * 4096
        self.naddr = 0

    def _falling(self):
        if self.state == "write" and self.nbit == 8:
            byte = self.shift & 0xFF
            if self.first_write:
                self.first_write, self.naddr, self.ptr = False, 1, byte << 8
            elif self.naddr == 1:
                self.naddr, self.ptr = 2, (self.ptr | byte) % len(self.mem)
            else:
                self.mem[self.ptr] = byte
                self.ptr = (self.ptr & ~31) | ((self.ptr + 1) & 31)
            self.acking = True
            self.drive_sda = 1
            return
        super()._falling()


EE_ADDR, EE_DATA = 0x0120, list(b"PEMU 24C")


async def eeprom_scenario(b):
    ee = M24c32()
    await i2c_setup(b, ee)
    a = list(EE_ADDR.to_bytes(2, "big"))
    await i2c_xfer(b, 0x50, a + EE_DATA)                         # page write
    assert await i2c_xfer(b, 0x50, list((EE_ADDR + 2).to_bytes(2, "big")), 1) == [EE_DATA[2]]  # random read
    assert await i2c_xfer(b, 0x50, a, 8) == EE_DATA              # sequential random read
    assert await i2c_xfer(b, 0x50, (), 1) == [0xFF]             # current address read (0x0128, erased)


def check_eeprom24xx():
    r = i2c_decode(record(eeprom_scenario), "eeprom24xx", {"chip": "st_m24c32"})
    got = texts(r, "eeprom24xx", {"byte-write", "page-write", "cur-addr-read", "random-read",
                                  "seq-random-read"})
    hx = " ".join("%02X" % x for x in EE_DATA)
    # The one-byte random read is labelled "Sequential random read": at the
    # pinned commit eeprom24xx tells the two apart by len(bytebuf) == 2,
    # which counts the address bytes, so it holds only for one-address-byte
    # parts (decide_on_seq_or_rnd_read). Address, length and data are right.
    want = ["Page write (addr=0120, 8 bytes): " + hx,
            "Sequential random read (addr=0122, 1 byte): %02X" % EE_DATA[2],
            "Sequential random read (addr=0120, 8 bytes): " + hx,
            "Current address read: FF"]
    ind.expect(got, want, "eeprom24xx")
    no_problems(r)
    return "page write 'PEMU 24C' at 0x0120, random read, sequential read back, current-address read"


# ----- 7. Real-time clock (ds1307): DS1307 -----

RTC_SET = [0x00, 0x30, 0x14, 0x04, 0x09, 0x12, 0x26]   # 14:30:00, day 4, 09.12.2026 (BCD, 24 h)


async def ds1307_scenario(b):
    rtc = I2cTarget(sc.SDA, sc.SCL, address=0x68, size=64)
    await i2c_setup(b, rtc)
    await i2c_xfer(b, 0x68, [0x00] + RTC_SET)                    # set the clock
    assert rtc.mem[:7] == RTC_SET
    rtc.mem[0] = 0x05                                           # five seconds later
    assert await i2c_xfer(b, 0x68, [0x00], 7) == [0x05] + RTC_SET[1:]


def check_ds1307():
    r = i2c_decode(record(ds1307_scenario), "ds1307")
    got = texts(r, "ds1307", {"read_date_time", "write_date_time"})
    ind.expect(got, ["Written date/time: Wednesday, 09.12.2026 14:30:00",
                     "Read date/time: Wednesday, 09.12.2026 14:30:05"], "ds1307")
    no_problems(r)
    return "set Wed 09.12.2026 14:30:00, read back 14:30:05"


# ----- 8. Temperature sensor (lm75): LM75 -----

class Lm75(I2cTarget):
    """LM75: the pointer register is 0 (temperature) at power-up and does not
    auto-increment, so every read starts at the temperature MSB."""

    def step(self, wires):
        n = len(self.log)
        out = super().step(wires)
        if len(self.log) > n and self.log[-1] == "start":
            self.ptr = 0
        return out


LM75_READS = [(0x19, 0x80, "25.5"), (0x7D, 0x00, "125.0"), (0x00, 0x80, "0.5")]   # datasheet table


async def lm75_scenario(b):
    lm = Lm75(sc.SDA, sc.SCL, address=0x48, size=4)
    await i2c_setup(b, lm)
    for msb, lsb, _ in LM75_READS:
        lm.mem[0:2] = [msb, lsb]                                # a new conversion
        assert await i2c_xfer(b, 0x48, (), 2) == [msb, lsb]


def check_lm75():
    r = i2c_decode(record(lm75_scenario), "lm75")
    got = texts(r, "lm75", "celsius")
    ind.expect(got, ["Temperature: %s °C" % t for *_, t in LM75_READS], "lm75")
    no_problems(r)
    return "reads 25.5, 125.0 and 0.5 C (9-bit codes 19 80, 7D 00, 00 80)"


# ----- 9. GPIO expander (mcp230xx): MCP23017 -----

async def mcp23017_scenario(b):
    gp = I2cTarget(sc.SDA, sc.SCL, address=0x20, size=0x16)
    gp.mem[0x13] = 0xC3                                         # the levels on port B's pins
    await i2c_setup(b, gp)
    await i2c_xfer(b, 0x20, [0x00, 0x00, 0xFF])                 # IODIRA = outputs, IODIRB = inputs
    await i2c_xfer(b, 0x20, [0x0D, 0xFF])                       # GPPUB: pull-ups on
    await i2c_xfer(b, 0x20, [0x12, 0x5A])                       # GPIOA = 5A
    assert await i2c_xfer(b, 0x20, [0x13], 1) == [0xC3]         # read GPIOB
    assert gp.mem[0x00:0x02] == [0x00, 0xFF] and gp.mem[0x12] == 0x5A


def check_mcp230xx():
    r = i2c_decode(record(mcp23017_scenario), "mcp230xx", {"type": "MCP23017"})
    got = texts(r, "mcp230xx", {"register_read", "register_write"})
    ind.expect(got, ["Write IODIRA: 00", "Write IODIRB: FF", "Write GPPUB: FF",
                     "Write GPIOA: 5A", "Read GPIOB: C3"], "mcp230xx")
    no_problems(r)
    return "IODIRA 00 / IODIRB FF, GPPUB FF, GPIOA 5A, read GPIOB C3"


# ----- 10. Modbus RTU on UART (modbus) -----

def crc16_modbus(data):
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return list(data) + [crc & 0xFF, crc >> 8]


# Modbus application protocol spec. V1.1b3, 6.3 and 6.6 (server 0x11 = 17)
MB_READ = crc16_modbus([0x11, 0x03, 0x00, 0x6B, 0x00, 0x03])
MB_READ_REPLY = crc16_modbus([0x11, 0x03, 0x06, 0x02, 0x2B, 0x00, 0x00, 0x00, 0x64])
MB_WRITE = crc16_modbus([0x11, 0x06, 0x00, 0x01, 0x00, 0x03])
CHAR = 11 * sc.UART_CPB         # 8N2: start, 8 data, 2 stop


async def modbus_scenario(b):
    srv = b.ui(UartSource(sc.UART_CPB, gap=1), sc.UART_RX_PIN - 8)   # 2 stop bits
    cfg = sc.EngineConfig(clkdiv=sc.UART_DIV, out_base=sc.UART_TX_PIN, set_base=sc.UART_TX_PIN,
                          set_count=1, out_right=True, x=7)
    await b.setup(0, sc.program("uart_tx"), 0, cfg)
    await b.write(A_PIN_SET, 1 << sc.UART_TX_PIN)
    await b.start(1)
    await b.run(4 * CHAR)
    for req, reply in ((MB_READ, MB_READ_REPLY), (MB_WRITE, MB_WRITE)):
        await b.stream(0, req, CHAR)            # one character every 11 bits: 8N2
        await b.run(CHAR + 4 * CHAR)            # the last character, then > 3.5 characters silent
        srv.queue.extend(reply)                 # the server answers
        await b.run((len(reply) + 4) * CHAR)


def check_modbus():
    tr = record(modbus_scenario)
    r = sigrok.decode("uart", tr, {"tx": sc.UART_TX_PIN, "rx": U(sc.UART_RX_PIN - 8)}, CLOCK,
                      {"baudrate": CLOCK / sc.UART_CPB, "stop_bits": 2.0},
                      stack=[("modbus", {})])
    assert MB_READ[-2:] == [0x76, 0x87], MB_READ          # the spec's example CRC
    ind.expect(sigrok.texts(r, "tx-data"), ind.hexes(MB_READ + MB_WRITE), "modbus request bytes")
    cs = texts(r, "modbus", {"cs-server-id", "cs-function", "cs-address", "cs-length",
                             "cs-data", "cs-crc"})
    scs = texts(r, "modbus", {"sc-server-id", "sc-function", "sc-address", "sc-length",
                              "sc-data", "sc-crc"})
    write = ["Slave ID: 17", "Function 6: Write Single Register", "Address 0x1 / 30001",
             "Register Value 0x3 / 3", "CRC correct"]
    ind.expect(cs, ["Slave ID: 17", "Function 3: Read Holding Registers",
                    "Start at address 0x6B / 30108", "Read 3 units of data", "CRC correct"] + write,
               "modbus requests (client -> server, chip TX)")
    ind.expect(scs, ["Slave ID: 17", "Function 3: Read Holding Registers", "Byte count: 6",
                     "0x022B / 555", "0x0000 / 0", "0x0064 / 100", "CRC correct"] + write,
               "modbus replies (server -> client)")
    no_problems(r)
    return "read holding regs 108-110 of server 17 (-> 555, 0, 100), write reg 2 = 3 (echoed); CRCs ok"


# ----- 11. JTAG on an STM32F1 (jtag_stm32) -----

class Stm32f1Jtag:
    """The STM32F10x JTAG chain (RM0008 31.5-31.6): TDI -> boundary-scan TAP
    (5-bit IR) -> Cortex-M3 JTAG-DP (4-bit IR, IDCODE 0x3BA00477) -> TDO.
    Each IR captures ...01. The DP's DPACC/APACC scans are 35 bits in
    {DATA[31:0], A[3:2], RnW} and capture {previous read result, ACK}; ACK
    OK/FAULT is 0b010 (ADIv5). A write to CTRL/STAT with CSYSPWRUPREQ and
    CDBGPWRUPREQ sets both ACK bits (read back as 0xF0000000)."""
    IDCODE = 0x3BA00477
    DP_IR = {"IDCODE": 0b1110, "DPACC": 0b1010, "APACC": 0b1011, "BYPASS": 0b1111}

    def __init__(self):
        self.state = m_jtag.TLR
        self.ir = self.DP_IR["IDCODE"] | 0b00001 << 4
        self.sr, self.n = 0, 0
        self.ctrl, self.result = 0, 0
        self.tdo, self.pending = 1, []
        self.prev, self.t, self.log = None, 0, []

    def _dr(self):
        dp, bs = self.ir & 0xF, self.ir >> 4
        bs_len = 1 if bs == 0b11111 else 32
        if dp == self.DP_IR["IDCODE"]:
            v, n = self.IDCODE, 32
        elif dp in (self.DP_IR["DPACC"], self.DP_IR["APACC"]):
            v, n = self.result << 3 | 0b010, 35
        else:
            v, n = 0, 1
        return v, n, n + bs_len

    def step(self, wires):
        self.t += 1
        now = (bit(wires, m_jtag.TCK), bit(wires, m_jtag.TMS), bit(wires, m_jtag.TDI))
        if self.prev is not None and now[0] != self.prev[0]:
            self._rise(now[1], now[2]) if now[0] else self._fall()
        self.prev = now
        while self.pending and self.pending[0][0] <= self.t:
            self.tdo = self.pending.pop(0)[1]
        return self.tdo

    def _rise(self, tms, tdi):
        st = self.state
        if st == m_jtag.CAP_DR:
            self.sr, _, self.n = self._dr()
        elif st == m_jtag.CAP_IR:
            self.sr, self.n = 0b00001 << 4 | 0b0001, 9
        elif st in (m_jtag.SH_DR, m_jtag.SH_IR):
            self.sr = (self.sr >> 1) | (tdi << (self.n - 1))
        self.state = m_jtag.NEXT[st][tms]

    def _fall(self):
        st = self.state
        if st == m_jtag.TLR:
            self.ir = self.DP_IR["IDCODE"] | 0b00001 << 4
        elif st == m_jtag.UPD_IR:
            self.ir = self.sr & 0x1FF
            self.log.append(("IR", self.ir))
        elif st == m_jtag.UPD_DR and (self.ir & 0xF) == self.DP_IR["DPACC"]:
            dp = self.sr & ((1 << 35) - 1)
            rnw, a, data = dp & 1, dp >> 1 & 3, dp >> 3
            self.log.append(("DPACC", rnw, a, data))
            if a == 1 and not rnw:                              # CTRL/STAT write
                self.ctrl = data | (0xA0000000 if data & 0x50000000 == 0x50000000 else 0)
                self.result = 0
            elif a == 1:
                self.result = self.ctrl
            elif a == 3:                                        # RDBUFF: reads as zero
                self.result = 0
        level = self.sr & 1 if st in (m_jtag.SH_DR, m_jtag.SH_IR) else 1
        self.pending.append((self.t + 1, level))


async def stm32_scenario(b):
    tap = Stm32f1Jtag()
    await b.setup(0, m_jtag.program("jtag"), 0, m_jtag.config())
    b.ui(tap, m_jtag.TDO_UI)
    await b.start(1)
    host = m_jtag.JtagHost(b)
    await host.reset()
    bypass = 0b11111 << 4
    assert await host.shift_ir(bypass | 0b1110, 9) == 0x11          # IDCODE; both IRs capture ...01
    assert await host.shift_dr(0, 33) == Stm32f1Jtag.IDCODE         # 32 + the BS TAP's bypass bit
    results = []
    for data, a, rnw in ((0x50000000, 1, 0), (0, 1, 1), (0, 3, 1)):  # power-up request, read, RDBUFF
        # IR = DPACC before every access (re-loading the same IR is legal;
        # jtag_stm32 decodes one DR scan per IR scan)
        await host.shift_ir(bypass | 0b1010, 9)
        out = await host.shift_dr(data << 3 | a << 1 | rnw, 36)
        results.append(out & ((1 << 35) - 1))
    assert [r & 7 for r in results] == [0b010] * 3
    assert results[2] >> 3 == 0xF0000000, hex(results[2] >> 3)


def check_jtag_stm32():
    tr = ind.from_idle(record(stm32_scenario), U(m_jtag.TDO_UI))
    r = sigrok.decode("jtag", tr, {"tck": m_jtag.TCK, "tms": m_jtag.TMS, "tdi": m_jtag.TDI,
                                   "tdo": U(m_jtag.TDO_UI)}, CLOCK, {},
                      stack=[("jtag_stm32", {})])
    got = texts(r, "jtag_stm32", "command")
    prev = "Previous transaction result: DATA: 0x%x, ACK: OK/FAULT"
    new = "New transaction: DATA: 0x%x, A: DP %s, RnW: %s request"
    ind.expect(got, ["IR: IDCODE", "IDCODE: 0x3ba00477 (ARM Ltd.: JTAG-DP/JTAG-DP)",
                     "IR: DPACC", new % (0x50000000, "CTRL/STAT", "Write"), prev % 0,
                     "IR: DPACC", new % (0, "CTRL/STAT", "Read"), prev % 0,
                     "IR: DPACC", new % (0, "RDBUFF", "Read"), prev % 0xF0000000], "jtag_stm32")
    fields = texts(r, "jtag_stm32", "field")
    assert "IR (BS TAP): BYPASS" in fields and "Manufacturer: ARM Ltd." in fields, fields
    no_problems(r)
    return "IDCODE 3BA00477 (ARM JTAG-DP), DPACC power-up request, CTRL/STAT reads F0000000"


# ----- 12. 1-Wire thermometer (ds28ea00): DS28EA00 on onewire_network -----

DS28_ROM_BODY = bytes([0x42, 0x5A, 0x3C, 0x00, 0x11, 0x22, 0x00])   # family 0x42
DS28_TEMP = 21.5


async def ds28ea00_scenario(b):
    dev = b.gpio(OneWireDevice(ext.OW_PIN, ext.OW_US, rom_body=DS28_ROM_BODY, temp_c=DS28_TEMP))
    await b.setup(0, ext.program("onewire"), 0, ext.ow_cfg())
    await b.start(1)
    rom = list(dev.rom)
    ok, st = await ext.ow_transaction(b, [0x55] + rom + [0x44], 1)    # MATCH ROM, CONVERT T, poll
    assert ok and st == b"\xff"                                      # conversion done
    ok, sp = await ext.ow_transaction(b, [0x55] + rom + [0xBE], 9)    # MATCH ROM, READ SCRATCHPAD
    assert ok and crc8_maxim(sp) == 0
    assert int.from_bytes(sp[:2], "little", signed=True) / 16 == DS28_TEMP
    assert not dev.errors, dev.errors


def check_ds28ea00():
    tr = record(ds28ea00_scenario)
    r = sigrok.decode("onewire_link", tr, {"owr": ext.OW_PIN}, ext.OW_US * 1e6, {},
                      stack=[("onewire_network", {}), ("ds28ea00", {})])
    got = texts(r, "ds28ea00")
    rom = DS28_ROM_BODY + bytes([crc8_maxim(DS28_ROM_BODY)])
    raw = int(DS28_TEMP * 16)
    sp = bytes([raw & 0xFF, raw >> 8, 0x4B, 0x46, 0x7F, 0xFF, 0x0C, 0x10])
    sp += bytes([crc8_maxim(sp)])
    rom_t = "ROM: 0x%016x" % int.from_bytes(rom, "little")
    ind.expect(got, ["Reset/presence: true", rom_t, "Function command: 0x44 'Convert temperature'",
                     "Temperature conversion status: 0xff",
                     "Reset/presence: true", rom_t, "Function command: 0xbe 'Read scratchpad'"] +
               ["Scratchpad data: 0x%02x" % x for x in sp], "ds28ea00")
    no_problems(r)
    return f"MATCH ROM {rom.hex()}, CONVERT T (done), READ SCRATCHPAD -> {DS28_TEMP} C, CRC ok"


# ----- the list -----

STACKED = [
    # (device, scenario, decoder stack, check)
    ("SPI flash", "stacked.spiflash", "spi > spiflash", check_spiflash),
    ("SD card SPI", "stacked.sd", "spi > sdcard_spi", check_sdcard_spi),
    ("LED driver", "stacked.max7219", "spi > max72xx", check_max72xx),
    ("ADC", "stacked.ltc2421", "spi > ltc242x", check_ltc242x),
    ("2.4 GHz radio", "stacked.nrf", "spi > nrf24l01", check_nrf24l01),
    ("EEPROM", "stacked.eeprom", "i2c > eeprom24xx", check_eeprom24xx),
    ("RTC", "stacked.ds1307", "i2c > ds1307", check_ds1307),
    ("Temp sensor", "stacked.lm75", "i2c > lm75", check_lm75),
    ("GPIO expander", "stacked.mcp23017", "i2c > mcp230xx", check_mcp230xx),
    ("Modbus RTU", "stacked.modbus", "uart > modbus", check_modbus),
    ("STM32 JTAG", "stacked.stm32", "jtag > jtag_stm32", check_jtag_stm32),
    ("1-Wire therm", "stacked.ds28ea00", "onewire_link > onewire_network > ds28ea00",
     check_ds28ea00),
]
