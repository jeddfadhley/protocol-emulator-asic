"""Host operations shared by the model and RTL benches.

A bench provides: async write(addr, value), async read(addr, pop=True),
async run(n), async run_until(cond, limit), async reset(strap=0) (before
the first clock only), plus gpio()/ui()/monitor() to attach device models.
This mixin adds the higher-level host operations. docs/programming.md,
"Test bench", documents them for programmers.
"""

from .host import config_writes, load_writes, start_writes
from .model import (A_BANK, A_DMA0, A_DMA0_ADDR, A_DMA0_COUNT, A_FLAG_CLR, A_FLAG_SET, A_FLAGS,
                    A_RAM_ADDR, A_RAM_DATA, R_FIFO, R_STATUS, bank_of, dma_word, engine_base)


class HostApi:
    async def apply(self, writes):
        for a, v in writes:
            await self.write(a, v)

    async def setup(self, engine, program, origin, cfg):
        await self.apply(load_writes(engine, program, origin))
        await self.apply(config_writes(engine, program, origin, cfg))

    async def start(self, mask, loopback=False):
        await self.apply(start_writes(mask, loopback))

    # v5 stage 4: engine 2's registers (and DMA channel 2's) are behind
    # BANK.ENG. These helpers set BANK for the access and put it back to 0,
    # so every other host access sees the v4 layout.
    async def banked(self, engine, op):
        b = bank_of(engine)
        if b:
            await self.write(A_BANK, b)
        r = await op()
        if b:
            await self.write(A_BANK, 0)
        return r

    async def push(self, engine, value):
        await self.banked(engine, lambda: self.write(engine_base(engine) + R_FIFO, value))

    async def pop(self, engine):
        return await self.banked(engine, lambda: self.read(engine_base(engine) + R_FIFO))

    async def status(self, engine):
        return await self.banked(engine, lambda: self.read(engine_base(engine) + R_STATUS, pop=False))

    async def send(self, engine, words, polls=100_000):
        """Push words, polling STATUS for TX FIFO space when needed. A push
        into a full TX FIFO is lost (only STATUS.TX_OVERFLOW records it), so
        use this rather than push() for more than one word. Gives up with
        TimeoutError after `polls` STATUS reads for one word; a read is 3
        clocks on the model bench, so raise `polls` (or poll yourself with
        run() between reads) for an engine that takes a word less often than
        every 300,000 clocks."""
        level = 4
        for w in words:
            for _ in range(polls):
                if level < 4:
                    break
                level = ((await self.status(engine)) >> 5) & 7
            else:
                raise TimeoutError("TX FIFO never drained")
            await self.push(engine, w)
            level += 1

    async def stream(self, engine, words, interval):
        """Push one word every `interval` clocks without polling: for real-time
        streams where the host knows the engine's consumption rate."""
        for w in words:
            t0 = self.cycles
            await self.push(engine, w)
            left = interval - (self.cycles - t0)
            if left < 0:
                raise RuntimeError("host too slow for this stream interval")
            await self.run(left)

    async def drain(self, engine, n, polls=100_000):
        """Pop n words from the RX FIFO, polling STATUS until each arrives."""
        out = []
        while len(out) < n:
            for _ in range(polls):
                level = ((await self.status(engine)) >> 8) & 7
                if level:
                    break
            else:
                raise TimeoutError(f"RX FIFO: got {len(out)} of {n} words")
            for _ in range(min(level, n - len(out))):
                out.append(await self.pop(engine))
        return out

    # ----- packet RAM, DMA and flags -----

    async def ram_write(self, addr, words):
        await self.write(A_RAM_ADDR, addr)
        burst = getattr(self, "write_burst", None)
        if burst:
            await burst(A_RAM_DATA, list(words))
        else:
            for w in words:
                await self.write(A_RAM_DATA, w)

    async def ram_read(self, addr, n):
        await self.write(A_RAM_ADDR, addr)
        burst = getattr(self, "read_burst", None)
        if burst and n:
            return await burst(A_RAM_DATA, n)
        return [await self.read(A_RAM_DATA) for _ in range(n)]

    async def dma(self, channel, addr, count, rx=False):
        if channel < 2:
            await self.write(A_DMA0 + channel, dma_word(addr, count, rx))
        else:  # v5 stage 4: channel 2 has only the wide registers, behind BANK.ENG
            await self.dma_wide(channel, addr, count, rx)

    async def dma_wide(self, channel, addr, count, rx=False):
        """Set a channel up through DMAn_ADDR/DMAn_COUNT (v5 1b): any RAM
        address, COUNT 0x7FF forever."""
        k = channel & 1

        async def op():
            await self.write(A_DMA0_ADDR + 2 * k, (addr & 1023) | int(bool(rx)) << 15)
            await self.write(A_DMA0_COUNT + 2 * k, count & 0x7FF)
        await self.banked(channel, op)

    async def dma_state(self, channel):
        """(ADDR, COUNT) of a DMA channel."""
        v = await self.read(A_DMA0 + channel, pop=False)
        return v & 127, (v >> 7) & 255

    async def flags(self):
        return await self.read(A_FLAGS, pop=False)

    async def flag_set(self, mask):
        await self.write(A_FLAG_SET, mask)

    async def flag_clr(self, mask):
        await self.write(A_FLAG_CLR, mask)
