"""Host side of ARM Serial Wire Debug on the `swd` firmware.

The firmware only shifts bits (see sw/programs/swd.pasm); this module builds
SWD packets from those shifts: request, turnaround, ACK, data and parity.
It works on any bench (model, RTL) or on the board through the same host API.

Multidrop (SWD v2, ADIv5.2 B4.3.4): several debug ports share one SWD bus
(the RP2040 has three) and wake up in the dormant state. `connect_multidrop`
sends SWD-to-dormant, the dormant-to-SWD wake-up (selection alert,
activation code 0x1A), a line reset and a TARGETSEL write; only the DP whose
TARGETID and instance match answers the next request. The sequences are the
ones in Arm ADIv5.2 (IHI0031) section B5.3 and OpenOCD src/jtag/swd.h
(swd_seq_swd_to_dormant, swd_seq_dormant_to_swd).
"""

from .periph_ext import SWD_FAULT, SWD_OK, SWD_WAIT, parity

ACK_NAMES = {SWD_OK: "OK", SWD_WAIT: "WAIT", SWD_FAULT: "FAULT"}

# ADIv5.2 B5.3.4: the 128-bit selection alert, sent least significant bit first
SELECTION_ALERT = 0x19BC0EA2_E3DDAFE9_86852D95_6209F392
ACTIVATION_SWD = 0x1A          # SW-DP activation code (8 bits, LSB first)
SWD_TO_DORMANT = 0xE3BC        # 16 bits, LSB first, after a line reset
JTAG_TO_SWD = 0xE79E           # SWJ-DP (e.g. STM32F1): 16 bits, LSB first, between line resets
TARGETSEL_REQ = 0x99           # DP write, address 0xC: start, A[3:2] = 11, even parity, park


def dpidr_fields(v):
    """ADIv5.2 B2.2.5 DPIDR: RAO bit 0, DESIGNER [11:1] (JEP106: ARM = 0x23B),
    VERSION [15:12] (2 = DPv2, which multidrop needs), MIN [16], PARTNO
    [27:20], REVISION [31:28]."""
    return {"rao": v & 1, "designer": (v >> 1) & 0x7FF, "version": (v >> 12) & 0xF,
            "min": (v >> 16) & 1, "partno": (v >> 20) & 0xFF, "revision": v >> 28}


class SwdError(Exception):
    pass


class SwdHost:
    def __init__(self, bench, engine=0):
        self.b, self.e = bench, engine

    async def write_bits(self, value, n):
        words = [(value >> (16 * i)) & 0xFFFF for i in range((n + 15) // 16)]
        await self.b.send(self.e, [(n - 1)] + words)

    async def read_bits(self, n):
        await self.b.send(self.e, [(n - 1) | 1 << 6])
        words = await self.b.drain(self.e, n // 16 + 1)
        value = 0
        for i, w in enumerate(words[:-1]):
            value |= w << (16 * i)
        rest = n % 16
        if rest:
            value |= (words[-1] >> (16 - rest)) << (16 * (n // 16))
        return value

    async def line_reset(self):
        """56 ones, then 8 idle cycles."""
        await self.write_bits((1 << 56) - 1, 56)
        await self.write_bits(0, 8)

    async def _request(self, apndp, rnw, addr):
        a2, a3 = (addr >> 2) & 1, (addr >> 3) & 1
        req = 1 | apndp << 1 | rnw << 2 | a2 << 3 | a3 << 4
        req |= parity(apndp | rnw << 1 | a2 << 2 | a3 << 3) << 5 | 1 << 7   # stop 0, park 1
        await self.write_bits(req, 8)
        ack = (await self.read_bits(4)) >> 1          # turnaround, then 3 ACK bits
        return ack

    async def read(self, apndp, addr):
        ack = await self._request(apndp, 1, addr)
        if ack != SWD_OK:
            await self.read_bits(1)                   # turnaround
            raise SwdError(ACK_NAMES.get(ack, f"no response ({ack:#05b})"))
        v = await self.read_bits(33)
        await self.read_bits(1)                       # turnaround
        await self.write_bits(0, 8)                   # idle cycles
        data, par = v & 0xFFFFFFFF, v >> 32
        if par != parity(data):
            raise SwdError(f"read parity error ({data:#010x})")
        return data

    async def write(self, apndp, addr, value, bad_parity=False):
        ack = await self._request(apndp, 0, addr)
        await self.read_bits(1)                       # turnaround
        if ack != SWD_OK:
            raise SwdError(ACK_NAMES.get(ack, f"no response ({ack:#05b})"))
        await self.write_bits(value | (parity(value) ^ bad_parity) << 32, 33)
        await self.write_bits(0, 8)

    async def dp_read(self, addr):
        return await self.read(0, addr)

    async def dp_write(self, addr, value):
        await self.write(0, addr, value)

    async def mem_write(self, address, value):
        await self.write(1, 0x04, address)            # TAR
        await self.write(1, 0x0C, value)              # DRW

    async def mem_read(self, address):
        await self.write(1, 0x04, address)
        await self.read(1, 0x0C)                      # posted: returns the previous result
        return await self.dp_read(0x0C)               # RDBUFF

    async def jtag_to_swd(self):
        """SWJ-DP select (ADIv5.2 B5.2.2): a line reset, 0xE79E, a line reset.
        An STM32F1 starts in JTAG mode and needs this; an SW-DP ignores it."""
        await self.write_bits((1 << 56) - 1, 56)
        await self.write_bits(JTAG_TO_SWD, 16)
        await self.line_reset()

    # ----- multidrop (SWD protocol version 2) -----

    async def swd_to_dormant(self):
        """A line reset, then the 16-bit SWD-to-dormant sequence."""
        await self.write_bits((1 << 56) - 1, 56)
        await self.write_bits(SWD_TO_DORMANT, 16)

    async def dormant_to_swd(self):
        """8 ones, the selection alert, 4 zeros, the SWD activation code, then
        a line reset (56 ones, 8 idle cycles)."""
        await self.write_bits(0xFF, 8)
        await self.write_bits(SELECTION_ALERT & ((1 << 64) - 1), 64)
        await self.write_bits(SELECTION_ALERT >> 64, 64)
        await self.write_bits(ACTIVATION_SWD << 4, 12)
        await self.line_reset()

    async def targetsel(self, value):
        """The TARGETSEL write: no DP drives the ACK, so the 5 turnaround and
        ACK cycles are clocked and ignored; then 32 data bits and parity."""
        await self.write_bits(TARGETSEL_REQ, 8)
        await self.read_bits(5)
        await self.write_bits(value | parity(value) << 32, 33)
        await self.write_bits(0, 8)

    async def connect_multidrop(self, targetsel):
        """Wake the bus, select one DP and read its DPIDR (raises SwdError
        if the selected DP does not answer)."""
        await self.swd_to_dormant()
        await self.dormant_to_swd()
        await self.targetsel(targetsel)
        return await self.dp_read(0x0)

    async def dp_read_bank(self, addr, bank):
        """A DP register behind SELECT.DPBANKSEL (DPv2: bank 2 at 0x4 is
        TARGETID, bank 3 at 0x4 is DLPIDR); SELECT goes back to 0."""
        await self.dp_write(0x8, bank & 0xF)
        v = await self.dp_read(addr)
        await self.dp_write(0x8, 0)
        return v
