"""The timing X-ray's analysis: probes, receiver models, inference.

Three receivers are analysed here, each in its own way:

UART devices (unknown insides). A family of receiver models with a few
"architecture" choices - oversampling N (4, 8, 16 ticks per bit), which
tick is sampled (m), one sample or a 3-sample majority vote, whether the
start bit is re-checked - and one continuous parameter, the receiver's
clock error. For each candidate the probability that a probe passes is
computed in closed form: the receiver's clock meets each frame at a random
phase (it is free-running), so the sample instants are (phase + k*N + m)
ticks after the start edge and the answer is the fraction of phases for
which the samples see the right levels. The measurements give a posterior
over all candidates (a grid: 88 architectures x 161 clock errors). Shots
are chosen adaptively, each one where the candidates disagree most
(expected information gain). One probe family is never used for fitting:
the classic baud-rate tolerance sweep. It is predicted from the fitted
model and then measured, as an honest check.

WS2812-style LEDs. A bit reads 1 when its high time is longer than the
LED's sampling delay D. With a free-running oscillator of period tau, the
rising edge is seen up to one tick late, so the probability of a 1 rises
from 0 to 1 over [D, D + tau]: the width of that ramp is the oscillator
period. D, tau, the reset time and the regenerated pulse widths are
measured; ns = D / tau ticks.

PEMU's own uart_rx and sigrok's uart decoder (known insides). Their exact
answer to any waveform is predicted from their code - uart_rx's instruction
timing, sigrok's sample-point formula - and compared with the measurement
cell by cell: they must agree exactly.
"""

import math
import random

import numpy as np

from .xray import Response, Stim, Wave, uart_wave

# ======================================================================
# UART probes
# ======================================================================
# A probe is a tuple, in units of the nominal bit:
#   ("G", k, a, w)    0xFF frame; the line is pulled low over
#                     [k + a, k + a + w) bits after the start edge (a glitch
#                     inside data bit k-1, i.e. frame bit k)
#   ("S", p)          a lone low pulse p bits long on the idle line
#   ("B", beta)       0x55 with every bit (1 + beta) long (baud error)
#   ("D", beta, d)    0x55, bits (1 + beta) long, every rising edge d late
# A shot carries R copies, 12 bits apart plus a random part of a bit.

FRAME_GAP = 12.0


def uart_frame_wave(w, t0, probe, bit):
    kind = probe[0]
    if kind == "G":
        _, k, a, wd = probe
        uart_wave(w, t0, 0xFF, bit)
        w.invert(t0 + (k + a) * bit, t0 + (k + a + wd) * bit)
    elif kind == "S":
        w.add(t0, 0).add(t0 + probe[1] * bit, 1)
    elif kind in ("B", "D"):
        tb = bit * (1 + probe[1])
        d = probe[2] * bit if kind == "D" else 0.0
        bits = [0] + [(0x55 >> i) & 1 for i in range(8)] + [1]
        prev = 1
        for i, b in enumerate(bits):
            if b != prev:
                w.add(t0 + i * tb + (d if b else 0.0), b)
            prev = b
    elif kind == "C":
        uart_wave(w, t0, probe[1], bit)
    else:
        raise ValueError(probe)


def uart_shot(probe, reps, bit, rng, lead=2.0):
    """A Stim with `reps` copies of `probe`, at random fractions of a bit
    apart (so a free-running receiver meets each at a new phase). Each
    start edge is on a whole clock, so a probe from uart_pool(bit) lands
    on exactly the same clocks relative to every start edge."""
    w = Wave(1)
    t = round(lead * bit)
    for _ in range(reps):
        uart_frame_wave(w, t, probe, bit)
        t += round((FRAME_GAP + rng.random()) * bit)
    return Stim(1, w.edges(), {"probe": probe, "reps": reps})


def uart_outcome(probe, reps, resp):
    """How many of the `reps` copies passed."""
    got = resp.bytes
    if probe[0] == "S":
        return min(len(got), reps)                       # pulses taken as a start
    want = 0xFF if probe[0] in ("G",) else (probe[1] if probe[0] == "C" else 0x55)
    return min(sum(1 for b in got if b == want), reps)


def uart_echo_cost(bit):
    return dict(tail=int(22 * bit), rx_div=max(0, round(bit / 8) - 1))


# ======================================================================
# The UART receiver model family (closed form)
# ======================================================================

N_PHASE = 64
ERR_GRID = np.round(np.arange(-0.04, 0.04 + 1e-9, 0.0005), 6)
UART_CLASSES = {
    "16x-3vote": (16, (7, 8, 9), True),
    "8x-3vote": (8, (3, 4, 5), True),
    "16x-1sample": (16, (8,), False),
    "8x-1sample": (8, (4,), False),
    "4x-1sample": (4, (2,), False),
}


def architectures():
    """Every receiver architecture the X-ray considers: (N, taps, verify).
    N = 0 stands for a receiver with no oversampling clock of its own (it
    samples at a fixed fraction of the bit after the start edge, to the
    clock: a logic-analyser decoder, or one sampling much faster than 16x);
    its "tap" is that fraction, in 32nds of a bit."""
    out = [(0, (k / 32,), v) for k in range(4, 29) for v in (False, True)]
    for n in (4, 8, 16):
        for m in range(1, n - 1):
            for taps in ((m,), (m - 1, m, m + 1)):
                if len(taps) == 3 and n == 4:
                    continue
                for verify in (False, True):
                    out.append((n, taps, verify))
    return out


ARCHS = architectures()


FINE = 1e4          # "clocks per bit" standing for continuous time when no baud is given


def p_pass(probe, n, taps, verify, err, bit=None):
    """Probability that one copy of `probe` passes, for a receiver with
    oversampling n, sampled ticks `taps`, start re-check `verify`, clock
    error `err` (array); `bit` = PEMU clocks per nominal bit. Shape: err.shape.

    Everything is counted in PEMU clocks from the start edge (clock 0), as
    the device sees it: its tick at real time x (clocks) is processed on
    clock ceil(x) and sees the line as it is then. Its first tick at or
    after the start edge comes at x = -1 + phase * tick (phase uniform), so
    a sample k * n + tap ticks later reads clock ceil(-1 + (phase + k*n +
    tap) * tick). (n = 0: no tick of its own; it reads clock ceil((k + tap)
    * bit), tap being a fraction of the bit.)"""
    bit = bit or FINE
    err = np.atleast_1d(np.asarray(err, dtype=float))
    if n == 0:
        unit, spread, off = 1, 0.0, 0.0
    else:
        unit, spread, off = n, 1.0, -1.0
    tc = (bit / (unit * (1 + err)))[:, None, None]           # a tick, in clocks
    phi = spread * ((np.arange(N_PHASE) + 0.5) / N_PHASE)[None, :, None]
    taps_a = np.array(taps, dtype=float)[None, None, :]
    need = (len(taps) + 1) // 2 if len(taps) > 1 else 1

    def clock(j, t=taps_a):
        return np.ceil(off + (phi + j * unit + t) * tc - 1e-9)

    kind = probe[0]
    if kind == "G":
        _, k, a, wd = probe
        g0, g1 = math.floor((k + a) * bit + 0.5), math.floor((k + a + wd) * bit + 0.5)
        ok = np.ones((len(err), N_PHASE), dtype=bool)
        for j in range(max(1, k - 1), min(8, k + 1) + 1):
            c = clock(j)
            ok &= ((c >= g0) & (c < g1)).sum(axis=2) < need
        return ok.mean(axis=1)
    if kind == "S":
        pc = math.floor(probe[1] * bit + 0.5)
        seen = clock(0, np.zeros((1, 1, 1)))[..., 0] < pc
        if verify:
            seen &= (clock(0) < pc).sum(axis=2) >= need
        return (seen & np.ones((len(err), 1), dtype=bool)).mean(axis=1)
    if kind in ("B", "D"):
        tb = 1 + probe[1]
        d = probe[2] if kind == "D" else 0.0
        edges = np.array([math.floor(i * tb * bit + (d * bit if i % 2 else 0) + 0.5)
                          for i in range(1, 10)])
        ok = np.ones((len(err), N_PHASE), dtype=bool)
        for j in range(1, 9):
            c = clock(j)
            level = np.searchsorted(edges, c, side="right") % 2
            low = (level == 0).sum(axis=2)
            want0 = ((0x55 >> (j - 1)) & 1) == 0
            ok &= (low >= need) if want0 else (low < need)
        return ok.mean(axis=1)
    raise ValueError(probe)


def uart_pool(bit=None):
    """The fixed pool of probes the adaptive search chooses from. With
    `bit` given, every edge of a probe is moved to a whole clock after the
    start edge (and probes PEMU cannot play are dropped), so the model is
    computed for exactly the waveform PEMU plays."""
    pool = []
    for k in (1, 8):
        for wd in (0.04, 0.10, 0.18):
            a = 0.03
            while a + wd <= 0.97 + 1e-9:
                pool.append(("G", k, round(a, 4), wd))
                a += 1 / 32
    for i in range(1, 20):
        pool.append(("S", round(0.05 * i, 3)))
    if bit is not None:          # drop probes PEMU cannot play at this baud
        pool = [snap(p, bit) for p in pool if playable(p, bit)]
    return pool


def snap(probe, bit):
    """The probe with its edges on whole clocks after the start edge."""
    if probe[0] == "G":
        _, k, a, w = probe
        g0, g1 = round((k + a) * bit), round((k + a + w) * bit)
        return ("G", k, g0 / bit - k, (g1 - g0) / bit)
    if probe[0] == "S":
        return ("S", round(probe[1] * bit) / bit)
    return probe


def playable(probe, bit):
    """Every edge at least 6 clocks from the next (replay's minimum; edges
    are rounded from absolute times, so a gap of g >= 6 stays >= 6)."""
    if probe[0] == "G":
        return min(probe[2], probe[3], 1 - probe[2] - probe[3]) * bit >= 6
    if probe[0] == "S":
        return probe[1] * bit >= 6
    return True


_TABLES = {}


def uart_table(pool, bit=None):
    """P[arch, err, probe] for the whole pool (computed once, then cached)."""
    key = (tuple(pool), bit)
    if key not in _TABLES:
        t = np.empty((len(ARCHS), len(ERR_GRID), len(pool)))
        for i, (n, taps, verify) in enumerate(ARCHS):
            for j, pr in enumerate(pool):
                t[i, :, j] = p_pass(pr, n, taps, verify, ERR_GRID, bit)
        _TABLES[key] = t
    return _TABLES[key]


LAPSE = 0.002            # floor on any probability: nothing is ever certain


def _loglik(p, k, r):
    p = np.clip(p, LAPSE, 1 - LAPSE)
    return k * np.log(p) + (r - k) * np.log1p(-p)


def _binom_pmf(p, r):
    """[..., r+1] binomial probabilities."""
    from math import comb
    ks = np.arange(r + 1)
    c = np.array([comb(r, k) for k in ks], dtype=float)
    p = np.clip(p, LAPSE, 1 - LAPSE)[..., None]
    return c * p ** ks * (1 - p) ** (r - ks)


def _entropy(q, axis=-1):
    q = np.clip(q, 1e-300, 1)
    return -(q * np.log(q)).sum(axis=axis)


class UartPosterior:
    """Bayesian bookkeeping over (architecture, clock error)."""

    def __init__(self, pool, bit=None):
        self.pool, self.bit = pool, bit
        self.table = uart_table(pool, bit)
        self._fine_key = None
        self.logp = np.zeros(self.table.shape[:2])
        self.data = []                         # (probe index, k, reps)

    def add(self, j, k, reps):
        self.data.append((j, k, reps))
        self.logp += _loglik(self.table[:, :, j], k, reps)

    def add_probe(self, probe, k, reps):
        """Data from a probe outside the pool: its column is computed now."""
        col = np.empty(self.table.shape[:2])
        for i, (n, taps, verify) in enumerate(ARCHS):
            col[i] = p_pass(probe, n, taps, verify, ERR_GRID, self.bit)
        self.pool = list(self.pool) + [probe]
        self.table = np.concatenate([self.table, col[:, :, None]], axis=2)
        self.add(len(self.pool) - 1, k, reps)

    def weights(self):
        w = np.exp(self.logp - self.logp.max())
        return w / w.sum()

    def entropy(self):
        return float(_entropy(self.weights().ravel()))

    def best_probe(self, reps, exclude=()):
        """The probe with the largest expected information gain."""
        w = self.weights().ravel()
        keep = w > w.max() * 1e-7
        w = w[keep] / w[keep].sum()
        tab = self.table.reshape(-1, len(self.pool))[keep]
        best, gain = None, -1
        for j in range(len(self.pool)):
            if j in exclude:
                continue
            pk = _binom_pmf(tab[:, j], reps)          # [theta, k]
            pred = w @ pk
            g = _entropy(pred) - w @ _entropy(pk)
            if g > gain:
                best, gain = j, g
        return best, gain

    def summary(self):
        """What the X-ray concludes, with odds and intervals."""
        w = self.weights()
        arch_w = w.sum(axis=1)
        i = int(arch_w.argmax())
        n, taps, verify = ARCHS[i]

        def odds(group):
            mass = {}
            for a, wa in zip(ARCHS, arch_w):
                mass[group(a)] = mass.get(group(a), 0) + wa
            best = group(ARCHS[i])
            other = max((v for g, v in mass.items() if g != best), default=0)
            return best, mass[best] / max(other, 1e-300)

        # The clock error, for this architecture, on a finer grid, from all
        # the data. The fine grid spans everything the coarse posterior
        # allows (its 99.9 % range, plus a coarse step each side), so with
        # little data the interval stays as wide as the data says.
        cond = w[i] / w[i].sum()
        ccdf = np.cumsum(cond)
        cstep = ERR_GRID[1] - ERR_GRID[0]
        a0 = float(ERR_GRID[np.searchsorted(ccdf, 0.0005)]) - cstep
        a1 = float(ERR_GRID[min(np.searchsorted(ccdf, 0.9995), len(ERR_GRID) - 1)]) + cstep
        fstep = max(0.00005, (a1 - a0) / 400)
        fine = np.round(np.arange(a0, a1 + 1e-12, fstep), 7)
        key = (i, len(self.data))
        if self._fine_key != key:
            counts = {}
            for j, k, r in self.data:
                kk, rr = counts.get(j, (0, 0))
                counts[j] = (kk + k, rr + r)
            ll = np.zeros(len(fine))
            for j, (k, r) in counts.items():
                ll += _loglik(p_pass(self.pool[j], n, taps, verify, fine, self.bit), k, r)
            self._fine_key, self._fine = key, ll
        pf = np.exp(self._fine - self._fine.max())
        pf /= pf.sum()
        cdf = np.cumsum(pf)
        lo = fine[np.searchsorted(cdf, 0.025)]
        hi = fine[min(np.searchsorted(cdf, 0.975), len(fine) - 1)]
        step = fine[1] - fine[0]
        mean = float((pf * fine).sum())
        m = taps[len(taps) // 2]
        return dict(
            n=n, taps=taps, votes=len(taps), tap=m, verify=verify,
            sample_point=m if n == 0 else (m + 0.5) / n,
            err=mean, err_lo=float(min(lo, mean - step / 2)), err_hi=float(max(hi, mean + step / 2)),
            p_arch=float(arch_w[i]),
            odds_n=odds(lambda a: a[0])[1], odds_votes=odds(lambda a: len(a[1]))[1],
            odds_tap=odds(lambda a: a[1])[1], odds_verify=odds(lambda a: a[2])[1],
            arch_index=i)

    def ppc(self, sims=2000, seed=0):
        """Posterior predictive check: how surprising is the data under the
        best model? Returns a p-value (small = nothing in the family fits).
        The deviance of the data from the best model is compared with the
        deviance of `sims` data sets simulated from that model. When the
        real data is more extreme than every simulation, the p-value is
        estimated from a normal tail fitted to the simulations (so it is not
        floored at 1 / (sims + 1))."""
        s = self.summary()
        i = s["arch_index"]
        e = int(np.argmin(np.abs(ERR_GRID - s["err"])))
        ps = np.clip(np.array([self.table[i, e, j] for j, _, _ in self.data]), LAPSE, 1 - LAPSE)
        ks = np.array([k for _, k, _ in self.data])
        rs = np.array([r for _, _, r in self.data])

        def dev(kk):
            sat = np.clip(kk / rs, LAPSE, 1 - LAPSE)
            return 2 * (_loglik(sat, kk, rs) - _loglik(ps, kk, rs)).sum(axis=-1)

        obs = float(dev(ks))
        rng = np.random.default_rng(seed)
        null = dev(rng.binomial(rs, ps, size=(sims, len(rs))))
        over = int((null >= obs).sum())
        if over:
            return (1 + over) / (sims + 1)
        z = (obs - null.mean()) / max(null.std(), 1e-9)
        return float(0.5 * math.erfc(z / math.sqrt(2)))

    def class_scores(self):
        """Log marginal likelihood of each named class (clock error free)."""
        out = {}
        for name, (n, taps, verify) in UART_CLASSES.items():
            i = ARCHS.index((n, tuple(taps), verify))
            lp = self.logp[i]
            out[name] = float(lp.max() + np.log(np.exp(lp - lp.max()).mean()))
        return out

    def predict(self, probe, samples=200, seed=0):
        """Posterior-averaged pass probability of any probe."""
        w = self.weights()
        rng = np.random.default_rng(seed)
        flat = rng.choice(w.size, size=samples, p=w.ravel())
        total = 0.0
        for f in flat:
            a, e = divmod(int(f), w.shape[1])
            n, taps, verify = ARCHS[a]
            total += float(p_pass(probe, n, taps, verify, ERR_GRID[e], self.bit)[0])
        return total / samples


async def uart_xray(link, bit, shots=36, reps=8, seed=0, pool=None, log=None, mode="uart",
                    cost=None, audit=True):
    """Characterise a UART receiver: adaptive shots, then the posterior.
    Returns the UartPosterior (call .summary()). mode "uart": a device that
    echoes, read back by uart_rx; "self": PEMU's own uart_rx."""
    pool = pool or uart_pool(bit)
    post = UartPosterior(pool, bit)
    rng = random.Random(seed)
    cost = cost or uart_echo_cost(bit)
    for s in range(shots):
        j, gain = post.best_probe(reps)
        probe = pool[j]
        r = await link.shot(uart_shot(probe, reps, bit, rng), mode, **cost)
        k = uart_outcome(probe, reps, r)
        post.add(j, k, reps)
        if log is not None:
            log.append((probe, k, post.entropy()))
    if audit:
        # The audit: a fixed, fine scan of a narrow glitch across the fitted
        # sample point, on bits 1 and 8. The adaptive shots are chosen to
        # tell the family's members apart; these are chosen to test the
        # family itself (the width and shape of the "box" a sample leaves),
        # so that the fit check can say "none of these fits".
        for probe in audit_probes(post.summary(), bit):
            r = await link.shot(uart_shot(probe, AUDIT_REPS, bit, rng), mode, **cost)
            post.add_probe(probe, uart_outcome(probe, AUDIT_REPS, r), AUDIT_REPS)
    return post


AUDIT_REPS = 24          # frames per audit shot (4 words each + 1 echo word)


def audit_probes(s, bit, width=0.04, span=0.09, step=1 / 64):
    """Glitches of `width` bits walked across the fitted sample instant of
    frame bits 1 and 8, `step` bits apart, +-`span` around it."""
    out = []
    for k in (1, 8):
        if s["n"] == 0:
            t = (k + s["tap"]) / (1 + s["err"]) - k
        else:
            t = (k * s["n"] + s["tap"] + 0.5) / (s["n"] * (1 + s["err"])) - k
        a = t - span - width / 2
        while a <= t + span - width / 2 + 1e-9:
            pr = ("G", k, round(a, 5), width)
            if 0.02 < a and a + width < 0.98 and playable(pr, bit):
                out.append(snap(pr, bit))
            a += step
    return out


async def uart_raster(link, bit, pool, reps, seed=0, order=None, log=None):
    """Probes from the pool in a fixed order, no choosing (the comparison
    for the adaptive search). Returns the posterior."""
    post = UartPosterior(pool, bit)
    rng = random.Random(seed)
    cost = uart_echo_cost(bit)
    for j in (order if order is not None else range(len(pool))):
        probe = pool[j]
        r = await link.shot(uart_shot(probe, reps, bit, rng), "uart", **cost)
        post.add(j, uart_outcome(probe, reps, r), reps)
        if log is not None:
            log.append((probe, post.data[-1][1], post.entropy()))
    return post


PPC_MIN = 1e-3           # below this, the data does not fit the best model
EDGE = 0.039             # a clock error this close to the grid's +-4 % end is suspect


def classify_uart(post, ppc_min=PPC_MIN):
    """Which named class is this device? Returns (name or "unknown", scores,
    reasons). "unknown" when the best model fits badly (posterior predictive
    p < ppc_min), when its clock error sits at the edge of the grid (a sign
    of a model forced to fit), or when the best named class is far worse
    than the best architecture of any kind."""
    sc = post.class_scores()
    best = max(sc, key=sc.get)
    s = post.summary()
    reasons = []
    p = post.ppc()
    if p < ppc_min:
        reasons.append(f"fit check p={p:.2g}")
    if abs(s["err"]) > EDGE:
        reasons.append(f"clock error {s['err']:+.2%} at the grid edge")
    lp = post.logp
    overall = float(lp.max() + np.log(np.exp(lp - lp.max()).mean(axis=1).max()))
    if overall - sc[best] > 10:
        reasons.append("no named class near the best architecture")
    return ("unknown" if reasons else best), sc, reasons


def discriminating_probe(a, b, err_a=0.0, err_b=0.0, bit=None):
    """The probe one receiver passes and the other fails most surely.
    a, b: (n, taps, verify); err_a, err_b: a clock error or a list of them
    (e.g. the ends of its 95 % interval): the probe must work for all.
    Returns (probe, P_a, P_b) (the worst case over the errors)."""
    err_a, err_b = np.atleast_1d(err_a), np.atleast_1d(err_b)
    cands = []
    for k in (1, 8):
        for wd in np.arange(0.02, 0.32, 0.01):
            for a0 in np.arange(0.02, 0.98 - wd, 0.005):
                cands.append(("G", k, round(float(a0), 4), round(float(wd), 3)))
    for p in np.arange(0.02, 0.98, 0.01):
        cands.append(("S", round(float(p), 3)))
    if bit is not None:
        cands = [snap(p, bit) for p in cands if playable(p, bit)]
    best = None
    for pr in cands:
        pa = float(p_pass(pr, *a, err_a, bit).min())
        pb = float(p_pass(pr, *b, err_b, bit).max())
        score = min(pa, 1 - pb)
        if best is None or score > best[0]:
            best = (score, pr, pa, pb)
    return best[1], best[2], best[3]


# ======================================================================
# PEMU's own uart_rx: the exact answer from its instruction timing
# ======================================================================
#
# Nothing here is fitted or calibrated: every constant follows from the
# documented rules (docs/isa.md) and the two programs' instruction counts.
#
# Rules used (isa.md):
#   R1 CTRL pulses (RESTART) act on the clock after the CTRL write (0x60).
#   R2 Restart resets the PC, TIME and the clock divider; with CLKDIV = D a
#      tick happens every D + 1 clocks (2.1). The divider counts the clocks
#      after restart; the refill gives a first tick max(2, D + 1) clocks later.
#   R3 For these programs, a zero-delay JMP to an uncached target takes
#      two ticks at CLKDIV 0, on either outcome. Self-loops, sequential
#      targets, WRAP_BOTTOM and TRAP keep 1 + delay. WAIT retries every tick.
#   R4 Loopback: a pin reads PIN_OUT with no synchronizer (1), so a value
#      written on clock c is read from clock c + 1.
#
# Let clock R be the restart clock (R1). Engine 1 (replay, CLKDIV 0) ticks
# on R + 2, R + 3, ... (R2). replay.pasm runs set, mov, pull, mov, then
# `mov pins, isr` on its 5th tick (R + 6): the starting level. Each later
# edge k costs exactly its interval I_k (6 loop ticks + a countdown of
# I_k - 6, replay.pasm), so edge k is written on clock R + 6 + S_k, where
# S_k = I_1 + ... + I_k is the edge's time in the Stim (stim.edges[k-1]).
# So: measure clocks u from R + 6; edge k is written at u = S_k and, by R4,
# engine 0 reads it from u = S_k + 1. (That is the "+ 1" in line() below.)
#
# Engine 0 (uart_rx, CLKDIV D) ticks first on R + max(2, D + 1), then every
# D + 1 (R2). In stimulus clocks this is
# u = max(2, D + 1) - 6 + j (D + 1). (That is tick() below.)
#
# uart_rx.pasm, tick by tick (R3), from the tick W on which `wait 0 pin 0`
# sees the line low:
#   W+1        set x, 7 [10]        (11 ticks)
#   W+12+8j    in pins, 1           data bit j (j = 0..7); jmp x-- [6] between
#   W+76       jmp pin, good        the stop bit
#   With D >= 1, good: W+77 in null, 8;  W+78 push;  W+79 back to `wait 0 pin 0`
#   bad:   W+77 set flag 0;  W+78 mov isr, null;  W+79 `wait 1 pin 0` until
#          the line is high (tick H);  H+1 jmp start;  H+2 `wait 0 pin 0`
# At D = 0, JMP pin, good at W+76 takes one extra tick on either outcome.
# JMP start targets WRAP_BOTTOM and still takes one.
# The X-ray then compares this with what the real firmware does on the
# model (and, later, the RTL): any slip in these constants would show up as
# whole rows of mismatched cells, and there are none.

def self_tail(div):
    """Clocks to run after the last stimulus edge in "self" mode."""
    return 100 * (div + 1)


def predict_uart_rx(stim, div, prev_level=1, limit=None):
    """The bytes PEMU's uart_rx pushes for this stimulus (in "self" mode)
    and whether it flags a framing error."""
    edges = stim.edges
    limit = limit if limit is not None else stim.end + self_tail(div)

    def line(u):
        if u < 1:
            return prev_level
        n = 0
        for e in edges:
            if e + 1 <= u:
                n += 1
            else:
                break
        return stim.level0 ^ (n & 1)

    def tick(j):
        return max(2, div + 1) - 6 + j * (div + 1)

    def first_tick(j, level):
        while tick(j) <= limit:
            if line(tick(j)) == level:
                return j
            j += 1
        return None

    out, fe, j = [], False, 0
    while True:
        w = first_tick(j, 0)
        branch_wait = int(div == 0)
        if w is None or tick(w + 79 + branch_wait) > limit:
            return out, fe
        value = 0
        for b in range(8):
            value |= line(tick(w + 12 + 8 * b)) << b
        if line(tick(w + 76)):
            out.append(value)
            j = w + 79 + branch_wait
        else:
            fe = True
            h = first_tick(w + 79 + branch_wait, 1)
            if h is None:
                return out, fe
            j = h + 2  # JMP start hits the configured wrap-bottom target


def self_glitch_stims(div, k, positions, width, phases=1, per_shot=14, byte=0xFF):
    """Stims for PEMU's own uart_rx: `byte` frames with a `width`-clock low
    glitch starting `pos` clocks into frame bit k, for every position, each
    at `phases` different start clocks (one clock apart)."""
    bit = 8 * (div + 1)
    frames = [(p, ph) for p in positions for ph in range(phases)]
    for s in range(0, len(frames), per_shot):
        w = Wave(1)
        t = 3 * bit + 1
        meta = []
        for p, ph in frames[s:s + per_shot]:
            t0 = t + ph
            uart_wave(w, t0, byte, bit)
            if width:
                w.invert(t0 + k * bit + p, t0 + k * bit + p + width)
            meta.append((p, ph))
            t += 12 * bit + 7
        yield Stim(1, w.edges(), {"frames": meta, "k": k, "width": width})


# ======================================================================
# sigrok's uart decoder: the exact answer from its source
# ======================================================================
# decoders/uart/pd.py (pinned commit, see pemu/sigrok.py): it waits for a
# falling edge (frame_start = the first low sample), then samples bit j at
#   ceil(frame_start + (bit_width - 1) * 0.5 + j * bit_width)
# (get_sample_point, sample_point 50 %); bit_width = samplerate / baudrate.
# A high start-bit sample is an invalid start bit: no data.

def sigrok_trace(stim, pad=8000):
    """One sample per clock (50 MHz), the stimulus as PEMU drives it."""
    out, level, k = [], stim.level0, 0
    for t in range(stim.end + pad):
        while k < len(stim.edges) and stim.edges[k] <= t:
            level ^= 1
            k += 1
        out.append(level)
    return out


def sigrok_decode(stim, baud, rate=50e6):
    from .. import sigrok
    res = sigrok.decode("uart", sigrok_trace(stim, int(14 * rate / baud)), {"rx": 0}, rate,
                        {"baudrate": baud})
    data = [d[2][0] for ss, es, name, kind, d in res if kind == "python" and d[0] == "DATA"]
    fe = any(kind == "python" and d[0] == "INVALID STOPBIT" for _, _, _, kind, d in res)
    return Response(data=data, framing=fe)


def predict_sigrok(stim, baud, rate=50e6):
    """(bytes, framing error seen) that sigrok's decoder will report."""
    bw = rate / baud
    trace = sigrok_trace(stim, int(14 * bw))
    n = len(trace)
    out, fe, s = [], False, 1
    while s < n:
        if not (trace[s - 1] == 1 and trace[s] == 0):
            s += 1
            continue
        fs = s
        pts = [math.ceil(fs + (bw - 1) * 0.5 + j * bw) for j in range(10)]
        if pts[-1] >= n:
            break
        if trace[pts[0]] != 0:
            s = pts[0] + 1                       # invalid start: look again from here
            continue
        out.append(sum(trace[pts[1 + b]] << b for b in range(8)))
        fe |= trace[pts[9]] == 0
        s = pts[9] + 1
    return out, fe


class SigrokLink:
    """sigrok's uart decoder as the device under test: the 'response' is
    what it decodes from the waveform PEMU would play."""

    def __init__(self, baud):
        self.baud = baud
        self.clocks = self.shots = self.edges_played = 0

    async def shot(self, stim, mode="uart", **_):
        self.shots += 1
        self.edges_played += len(stim.edges)
        return sigrok_decode(stim, self.baud)


# ======================================================================
# WS2812: shots, decoding, model
# ======================================================================
# A shot: a reset-long low (lead), 24 nominal bits that LED 1 keeps for
# itself, then 16 bits it forwards: R0 R1 T T T T T T R0 R1 T T T T T T.
# R0/R1 are nominal reference bits (to tell the LED's own 0 from its own
# 1 on its data out); the 12 T bits are the test bits.

NOM_T0H, NOM_T1H, NOM_PERIOD = 20, 40, 62.5         # clocks: 400 / 800 / 1250 ns
REF_T0H, REF_T1H = 15, 50       # reference bits: 300 / 1000 ns, far from any threshold
FWD = ["R0", "R1"] + ["T"] * 6 + ["R0", "R1"] + ["T"] * 6
TEST_IDX = [i for i, f in enumerate(FWD) if f == "T"]


def ws_shot(test_highs, lead, test_periods=None, gap=None, own_bits=24):
    """test_highs: 12 high times (clocks) for the test bits; test_periods:
    their periods (default nominal). gap: if given, a low of `gap` clocks
    between LED 1's 24 bits and the forwarded 16 (the reset probe)."""
    test_periods = test_periods or [NOM_PERIOD] * 12
    w = Wave(0)
    t = float(lead)
    own = [(k % 2) for k in range(own_bits)]
    for b in own:
        w.add(t, 1).add(t + (NOM_T1H if b else NOM_T0H), 0)
        t += NOM_PERIOD
    if gap is not None:          # low for `gap` clocks after the last own bit
        last_high = NOM_T1H if own[-1] else NOM_T0H
        t += gap - (NOM_PERIOD - last_high)
    ti = 0
    for f in FWD:
        if f == "T":
            h, per = test_highs[ti], test_periods[ti]
            ti += 1
        else:
            h, per = (REF_T1H if f == "R1" else REF_T0H), NOM_PERIOD
        w.add(t, 1).add(t + h, 0)
        t += per
    edges = w.edges()
    # LED 1 forwards nothing before the first rising edge after its own bits
    return Stim(0, edges, {"lead": lead, "highs": list(test_highs), "gap": gap,
                           "after": edges[2 * own_bits]})


def ws_parse(resp, stim=None):
    """The forwarded 16 bits: dict(bits, widths, rises) or None when LED 1
    did not forward exactly 16 pulses."""
    pulses = resp.pulses(1)
    if len(pulses) != len(FWD):
        return None
    widths = [w for _, w in pulses]
    w0 = [widths[i] for i, f in enumerate(FWD) if f == "R0"]
    w1 = [widths[i] for i, f in enumerate(FWD) if f == "R1"]
    cut = (max(w0) + min(w1)) / 2
    if min(w1) <= max(w0):
        return None
    bits = [int(w > cut) for w in widths]
    out = dict(bits=bits, widths=widths, rises=[s for s, _ in pulses], cut=cut)
    if stim is not None:
        din = [e for i, e in enumerate(stim.edges) if i % 2 == 0][-len(FWD):]
        out["latency"] = [r - d for r, d in zip(out["rises"], din)]
    return out


def ws_decode(resp):
    """The 12 test bits as read by LED 1 (None if not 16 pulses)."""
    p = ws_parse(resp)
    return None if p is None else [p["bits"][i] for i in TEST_IDX]


def ws_ramp_fit(data, tau=None):
    """Fit P(1 | high time h) = clip((h - D) / tau, 0, 1) to [(h, ones, n)].
    Returns dict(D, tau, D_lo, D_hi, tau_lo, tau_hi) in clocks (95 %).
    With `tau` given, only D is fitted."""
    hs = np.array([h for h, _, _ in data], dtype=float)
    ks = np.array([k for _, k, _ in data], dtype=float)
    ns = np.array([n for _, _, n in data], dtype=float)
    lo_h = hs[ks < ns].max() if (ks < ns).any() else hs.min()
    hi_h = hs[ks > 0].min() if (ks > 0).any() else hs.max()
    D = np.arange(min(lo_h, hi_h) - 14, max(lo_h, hi_h) + 2, 0.02)
    T = np.arange(0.02, 14, 0.02) if tau is None else np.array([tau])
    p = np.clip((hs[None, None, :] - D[:, None, None]) / T[None, :, None], 0, 1)
    ll = _loglik(p, ks, ns).sum(axis=2)
    w = np.exp(ll - ll.max())
    w /= w.sum()
    i, j = np.unravel_index(int(ll.argmax()), ll.shape)

    def ci(marg, grid):
        c = np.cumsum(marg)
        return float(grid[np.searchsorted(c, 0.025)]), float(grid[min(np.searchsorted(c, 0.975),
                                                                     len(grid) - 1)])
    dlo, dhi = ci(w.sum(axis=1), D)
    tlo, thi = ci(w.sum(axis=0), T)
    return dict(D=float(D[i]), tau=float(T[j]), D_lo=dlo, D_hi=dhi, tau_lo=tlo, tau_hi=thi,
                D_mean=float((w.sum(axis=1) * D).sum()), tau_mean=float((w.sum(axis=0) * T).sum()))


async def ws_xray(link, log=None, reps_window=14, period_check=True):
    """Characterise a WS2812-style LED on `link` (record mode).
    Returns a dict of findings (times in ns)."""
    shots = []

    async def fire(stim, after):
        r = await link.shot(stim, "record", after=after)
        shots.append((stim, r))
        return r

    after_own = 24 * NOM_PERIOD
    # 1. Reset time: the smallest gap after which LED 1 starts over.
    #    Bisection on the gap; the lead-in only needs to exceed the
    #    shortest gap seen to reset, so later shots get cheaper.
    lead = 65535
    lo, hi = 6, 65000            # forwards after a gap of lo; resets after hi
    hi_known = False
    while hi - lo > max(2, lo // 50):
        g = hi if not hi_known else int(math.sqrt(lo * hi)) if hi > 4 * lo else (lo + hi) // 2
        r = await fire(ws_shot([NOM_T1H] * 12, lead, gap=g), after_own)
        n = len(r.pulses(1))
        if n == len(FWD):
            if not hi_known:
                return dict(error="no reset within 1.3 ms")
            lo = g
        elif n == 0:
            hi, hi_known = g, True
            lead = min(65535, int(hi * 1.25) + 200)
        else:
            return dict(error=f"{n} pulses forwarded in the reset probe")
    reset = (lo, hi)

    # 2. The sampling threshold: bisection on the test bits' high time for
    #    the point where half of them read 1, then a window around it.
    async def ones(h, period=NOM_PERIOD):
        # The test bits' periods differ by 0-7 clocks, so each meets the
        # LED's oscillator at a different phase: if the bit period happened
        # to be a whole number of its ticks, equal periods would all hit
        # the same phase and the ramp would show one phase, not all of them.
        per = [max(period, h + 6) + (5 * i) % 8 for i in range(12)]
        r = await fire(ws_shot([h] * 12, lead, test_periods=per), after_own)
        b = ws_decode(r)
        return None if b is None else sum(b)

    a, b_ = 7, 56                  # all 0 at a, all 1 at b_
    while b_ - a > 1:
        m = (a + b_) // 2
        k = await ones(m)
        if k is None:
            return dict(error="LED did not forward 16 bits")
        if k > 6:
            b_ = m
        else:
            a = m
    data = []
    for h in range(max(7, b_ - reps_window), b_ + reps_window):
        k = await ones(h)
        data.append((h, k, 12))
    fit = ws_ramp_fit(data)
    res = dict(reset_lo_us=reset[0] * 0.02, reset_hi_us=reset[1] * 0.02, ramp=data, fit=fit)

    # 3. Does the threshold depend on the bit period? (it should not)
    if period_check:
        a, b_ = 7, 56
        while b_ - a > 1:
            m = (a + b_) // 2
            k = await ones(m, period=2 * NOM_PERIOD)
            if k > 6:
                b_ = m
            else:
                a = m
        res["h50_long_period"] = b_

    # 4. The LED's own output timing, from every forwarded pulse seen.
    w0, w1, lat = [], [], []
    for stim, r in shots:
        p = ws_parse(r, stim)
        if p is None:
            continue
        for i, f in enumerate(FWD):
            (w1 if p["bits"][i] else w0).append(p["widths"][i])
        lat += p["latency"]
    res.update(out0=float(np.mean(w0)), out1=float(np.mean(w1)),
               lat_min=min(lat), lat_max=max(lat), lat_var=float(np.var(lat)), n_lat=len(lat),
               n_pulses=len(w0) + len(w1),
               shots=len(shots))
    return res


def ws_report(res):
    """Turn ws_xray's numbers into the LED's insides (ns).

    The oscillator period comes from three measurements. Two give it
    roughly: the ramp width, and the spread of the in-to-out delay (the
    LED sees each rising edge 0 to 1 tick late, uniformly, so the delay's
    variance is tau^2 / 12, plus 1/12 for PEMU's own one-clock steps; over
    hundreds of pulses that gives tau to about 3 %). The third is exact but
    ambiguous: the regenerated pulse widths are whole numbers of ticks
    (out0 = a * tau, out1 = b * tau), averaged over hundreds of pulses so
    known to a fraction of a clock, but tau/2 or 3 tau/4 fit them as well.
    So: among the whole-number pairs (a, b) that fit the widths, take the
    one nearest the rough estimate."""
    f = res["fit"]
    o0, o1 = res["out0"], res["out1"]
    tau_var = math.sqrt(max(12 * res["lat_var"] - 1, 0.01))
    # A free-running oscillator shows twice: a ramp wider than one clock, and
    # in-to-out delays spread over a tick. An edge-triggered timer has
    # neither (its delays vary by at most PEMU's own one clock).
    free = f["tau_lo"] > 1.0 or res["lat_max"] - res["lat_min"] >= 2
    rep = dict(threshold_ns=f["D_mean"] * 20, threshold_ns_ci=(f["D_lo"] * 20, f["D_hi"] * 20),
               free=free, out0_ns=o0 * 20, out1_ns=o1 * 20,
               reset_us=(res["reset_lo_us"], res["reset_hi_us"]),
               lat_spread_ns=(res["lat_max"] - res["lat_min"]) * 20,
               tau_ns=None, ns=None, tau_ramp_ns=f["tau_mean"] * 20, tau_spread_ns=tau_var * 20)
    if not free:
        return rep
    s_ramp = max((f["tau_hi"] - f["tau_lo"]) / 4, 0.1)
    s_var = max(0.04 * tau_var, 0.1)
    rough = (f["tau_mean"] / s_ramp ** 2 + tau_var / s_var ** 2) / (1 / s_ramp ** 2 + 1 / s_var ** 2)
    sd = (1 / s_ramp ** 2 + 1 / s_var ** 2) ** -0.5
    best = None
    for a in range(1, 25):
        for b in range(a + 1, 50):
            tau = (o0 + o1) / (a + b)
            if abs(o0 / tau - a) > 0.2 or abs(o1 / tau - b) > 0.2:
                continue
            z = abs(tau - rough) / sd
            if best is None or z < best[0]:
                best = (z, a, b, tau)
    if best is None:
        return rep
    z, a, b, tau = best
    # with tau known, the ramp pins the threshold down much better
    g = ws_ramp_fit(res["ramp"], tau=tau)
    rep.update(tau_ns=tau * 20, ticks=(a, b), tau_z=z, ns=round(g["D_mean"] / tau),
               tau_ns_ci=(f["tau_lo"] * 20, f["tau_hi"] * 20),
               threshold_ns=g["D_mean"] * 20, threshold_ns_ci=(g["D_lo"] * 20, g["D_hi"] * 20),
               threshold_free_tau_ns=f["D_mean"] * 20)
    return rep


WS_CLASS_TEMPLATES = {
    # name: test on a report
    "WS2812B": dict(free=True, tau=(90, 120), reset=(240, 310), threshold=(520, 720)),
    "SK6812": dict(free=True, tau=(145, 175), reset=(65, 95), threshold=(420, 540)),
    "clone": dict(free=False, tau=None, reset=(15, 45), threshold=(560, 720)),
}


def classify_ws(rep):
    """Which named variant does this report match? ("unknown" if none)."""
    best, score = "unknown", None
    for name, c in WS_CLASS_TEMPLATES.items():
        if c["free"] != rep["free"]:
            continue
        miss = 0.0
        if c["tau"]:
            miss += _out(rep["tau_ns"], c["tau"])
        miss += _out((rep["reset_us"][0] + rep["reset_us"][1]) / 2, c["reset"])
        miss += _out(rep["threshold_ns"], c["threshold"])
        if score is None or miss < score:
            best, score = name, miss
    if score is None or score > 0.15:
        return "unknown"
    return best


def _out(v, rng):
    lo, hi = rng
    if v < lo:
        return (lo - v) / (hi - lo)
    if v > hi:
        return (v - hi) / (hi - lo)
    return 0.0
