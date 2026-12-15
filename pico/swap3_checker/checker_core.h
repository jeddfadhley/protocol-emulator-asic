// swap3 checker: the judging logic, free of hardware, so the same code runs
// on the XIAO (main.c) and on the host (host_harness.c, fed by
// sw/tests/test_swap3_checker.py with stamps from pemu.piosim).
#pragma once
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "swap3_tables.h"

#define NS(c) ((c) * 5u)              // cycles (5 ns at 200 MHz) -> ns
#define CYC(ns) ((ns) / 5u)

// ---------------------------------------------------------------- edge times
#define X0 0xFFFFFFFFu
typedef struct {
    uint32_t last_x;
    uint32_t wraps;
    uint64_t extra;
    int level;           // level after the last edge
} stamp_t;

// Edge time in cycles since arm (+0/+1). See swap3.pio.
static inline uint64_t stamp_time(stamp_t *s, uint32_t x) {
    if (x > s->last_x) s->wraps++;
    s->last_x = x;
    uint64_t counts = ((uint64_t)s->wraps << 32) + (uint32_t)(X0 - x);
    int rise = !s->level;
    uint64_t t = 2 * counts + s->extra + s->wraps - (rise ? 1 : 2);
    s->extra += rise ? 2 : 1;
    s->level = rise;
    return t;
}

// ---------------------------------------------------------------- results
typedef struct {
    uint32_t n;
    uint32_t min, max;
    uint64_t sum;
} ivs_t;

static inline void iv_add(ivs_t *v, uint32_t d) {
    if (!v->n || d < v->min) v->min = d;
    if (!v->n || d > v->max) v->max = d;
    v->sum += d;
    v->n++;
}

// Core 0 (UART, WS2812) and the I2C IRQ (on core 0) write R; report() runs
// on core 0 too. Core 1's results live in C1 and reach the report through a
// snapshot (C1S) that core 1 takes between batches (main.c), so the report
// never sees a half-updated 64-bit sum.
static struct {
    // UART
    uint32_t frames, seq_err, framing, first_byte;
    ivs_t uart_iv;
    // WS2812 (widths in cycles; the report gives ns)
    uint32_t ws_phases, ws_bits, ws_bytes, ws_byte_err, ws_partial, ws_high_bad, ws_low_bad;
    uint32_t h0_min, h0_max, h1_min, h1_max, lo_min, lo_max;
    // I2C
    uint32_t i2c_wr_ok, i2c_wr_bad, i2c_rd, i2c_finish, i2c_ptr;
} R;

typedef struct {
    uint32_t sck_rises;
    ivs_t sck_iv;
    uint32_t spi_words, spi_err, spi_first_bad;
} c1_t;
static c1_t C1, C1S;

static inline void core1_snapshot(void) { C1S = C1; }

// ---------------------------------------------------------------- UART (core 0)
static struct {
    stamp_t st, st_late;    // the two UART stamp copies (swap3.pio, lo_late)
    int in_frame, bit, have_prev, lvl;
    uint64_t t0, prev_start;
    uint32_t val, last;
    int bad;
} U;

#define UART_BIT CYC(SWAP3_UART_BIT_NS)    // 1,728 cycles

static void uart_edge(uint64_t t, int newlvl) {
    while (U.in_frame) {
        uint64_t c = U.t0 + (uint64_t)(2 * U.bit + 1) * UART_BIT / 2;
        if (c >= t) break;
        int b = U.lvl;
        if (U.bit == 0) {
            if (b != 0) U.bad = 1;
        } else if (U.bit <= 8) {
            U.val |= (uint32_t)b << (U.bit - 1);
        } else {
            if (b != 1) U.bad = 1;
            if (U.bad) R.framing++;
            if (R.frames == 0) R.first_byte = U.val;
            else if (U.val != ((U.last + 1) & 0x7F)) R.seq_err++;
            U.last = U.val;
            R.frames++;
            U.in_frame = 0;
            break;
        }
        U.bit++;
    }
    U.lvl = newlvl;
    if (!U.in_frame && newlvl == 0) {
        if (U.have_prev) iv_add(&R.uart_iv, (uint32_t)(t - U.prev_start));
        U.prev_start = t;
        U.have_prev = 1;
        U.in_frame = 1;
        U.t0 = t;
        U.bit = 0;
        U.val = 0;
        U.bad = 0;
    }
}

// ---------------------------------------------------------------- WS2812 (core 0)
// Every edge is stamped (edge_stamp), and only differences are needed, so
// this runs in 32 bits: with d = X counts between two stamps, a high (rise
// to fall) is 2d + 1 cycles and a low (fall to rise) 2d + 2 (swap3.pio: the
// rise's `in` and the fall's `in` are the uncounted cycles). 800 kbit/s is
// 1.6 M stamps a second, so this is the hot path on core 0.
static struct {
    uint32_t prev;       // last stamp
    int level;           // level after the last edge
    int in_phase;
    uint32_t idx, nbits, cur;
} W;

#define WS_GAP_D 4999u   // a low of 2d + 2 > 10,000 cycles (50 us) ends a phase

static inline void mm(uint32_t *mn, uint32_t *mx, uint32_t v) {
    if (!*mn || v < *mn) *mn = v;
    if (v > *mx) *mx = v;
}

static void ws_end_phase(void) {
    if (W.in_phase && (W.nbits & 7)) R.ws_partial++;
    W.in_phase = 0;
}

static inline void ws_stamp(uint32_t x) {
    uint32_t d = W.prev - x;
    W.prev = x;
    if (!W.level) {                                  // rise: the low before it
        W.level = 1;
        if (!W.in_phase || d > WS_GAP_D) {
            ws_end_phase();
            W.in_phase = 1;
            R.ws_phases++;
            W.idx = 0;
            W.nbits = 0;
            W.cur = 0;
        } else {
            uint32_t c = 2 * d + 2;
            mm(&R.lo_min, &R.lo_max, c);
            if (c < CYC(580u) || c > CYC(1000u)) R.ws_low_bad++;
        }
    } else {                                         // fall: the high before it
        W.level = 0;
        uint32_t c = 2 * d + 1;
        uint32_t bit;
        if (c >= CYC(220u) && c <= CYC(380u)) {
            bit = 0;
            mm(&R.h0_min, &R.h0_max, c);
        } else if (c >= CYC(580u) && c <= CYC(1000u)) {
            bit = 1;
            mm(&R.h1_min, &R.h1_max, c);
        } else {
            R.ws_high_bad++;
            bit = c > CYC(480u);
        }
        W.cur = W.cur << 1 | bit;
        W.nbits++;
        R.ws_bits++;
        if ((W.nbits & 7) == 0) {
            uint8_t want = swap3_ws_hi[(SWAP3_WS_BASE + W.idx) & 1023];
            if ((W.cur & 0xFF) != want) R.ws_byte_err++;
            W.idx++;
            R.ws_bytes++;
        }
    }
}

// ---------------------------------------------------------------- SCK + SPI (core 1)
// SCK is stamped on rises only (rise_stamp): one word a period, and a
// period is 2 * (x_prev - x) + 3 cycles, + 1 if X passed 0 in between
// (swap3.pio). ~1 M words a second at 961.5 kHz.
static struct {
    uint32_t prev;
    int have;
} K;

static inline void sck_rise(uint32_t x) {
    if (K.have) iv_add(&C1.sck_iv, 2 * (K.prev - x) + 3 + (x > K.prev));
    K.prev = x;
    K.have = 1;
    C1.sck_rises++;
}

static inline void spi_word(uint32_t w) {
    uint16_t got = (uint16_t)w;
    if (got != swap3_ring[C1.spi_words % SWAP3_RING]) {
        if (!C1.spi_err) C1.spi_first_bad = C1.spi_words;
        C1.spi_err++;
    }
    C1.spi_words++;
}

// One UART edge from both copies: `x` from the copy that started at `lo`/`hi`,
// `xl` from the one a cycle behind. Each is the edge's cycle + 0/+1 in its
// own time base; the late copy's base starts one cycle later, so its time is
// t + 1, and the earlier of the two is the edge's cycle (+0).
static inline void uart_pair(uint32_t x, uint32_t xl) {
    int rise = !U.st.level;
    uint64_t t = stamp_time(&U.st, x);
    uint64_t tl = stamp_time(&U.st_late, xl) + 1;
    uart_edge(t < tl ? t : tl, rise);
}


// ---------------------------------------------------------------- I2C target events
static struct {
    int have_ptr;
    uint8_t ptr;
} T;

static void i2c_rx_byte(uint8_t b) {
    if (!T.have_ptr) {
        T.ptr = b;
        T.have_ptr = 1;
        R.i2c_ptr++;
    } else {
        if (b == swap3_target[T.ptr]) R.i2c_wr_ok++;
        else R.i2c_wr_bad++;
        T.ptr++;
    }
}

static uint8_t i2c_tx_byte(void) {
    R.i2c_rd++;
    return swap3_target[T.ptr++];
}

static void i2c_finish(void) {
    T.have_ptr = 0;
    R.i2c_finish++;
}

// ---------------------------------------------------------------- arm
// Levels of UART, SCK and WS2812 at the start (the PIO programs' entry).
static void checker_reset(int uart, int sck, int ws) {
    memset(&R, 0, sizeof R);
    memset(&C1, 0, sizeof C1);
    memset(&C1S, 0, sizeof C1S);
    memset(&U, 0, sizeof U);
    memset(&W, 0, sizeof W);
    memset(&K, 0, sizeof K);
    memset(&T, 0, sizeof T);
    U.st.last_x = U.st_late.last_x = W.prev = X0;
    U.st.level = U.st_late.level = U.lvl = uart;
    W.level = ws;
    (void)sck;           // rise_stamp needs no level: only rises push
}

// ---------------------------------------------------------------- report
static uint32_t iv_dev(const ivs_t *v) {
    // max |interval - mean| in cycles, from min/max/sum (rounded up)
    if (v->n == 0) return 0xFFFFFFFFu;
    uint64_t mean_x = v->sum;                 // mean * n
    uint64_t hi = (uint64_t)v->max * v->n - mean_x, lo = mean_x - (uint64_t)v->min * v->n;
    uint64_t d = hi > lo ? hi : lo;
    return (uint32_t)((d + v->n - 1) / v->n);
}

// `rings`: a JSON member list for the firmware's ring diagnostics ("" on the
// host). Core 1's results come from the snapshot C1S.
static void report(unsigned long sys_hz, int over, int armed, const char *rings) {
    const c1_t *k = &C1S;
    uint32_t ud = iv_dev(&R.uart_iv), sd = iv_dev(&k->sck_iv);
    uint32_t partial = R.ws_partial + (W.in_phase && (W.nbits & 7));   // the last phase too
    int go = armed && !over && R.frames > 0 && !R.seq_err && !R.framing && R.first_byte == 0
             && ud <= 2 && k->sck_rises > 0 && sd <= 2 && k->spi_words > 0 && !k->spi_err
             && R.ws_phases > 0 && !R.ws_byte_err && !partial && !R.ws_high_bad
             && !R.ws_low_bad && !R.i2c_wr_bad && R.i2c_wr_ok > 0;
    printf("{\"checker\":\"swap3\",\"version\":2,\"sys_hz\":%lu,\"cycle_ns\":5,"
           "\"overrun\":%d,%s"
           "\"uart\":{\"frames\":%lu,\"seq_err\":%lu,\"framing\":%lu,\"first_byte\":%lu,"
           "\"iv_n\":%lu,\"iv_min\":%lu,\"iv_max\":%lu,\"iv_sum\":%llu,\"iv_dev\":%lu},",
           sys_hz, over, rings,
           (unsigned long)R.frames, (unsigned long)R.seq_err, (unsigned long)R.framing,
           (unsigned long)R.first_byte, (unsigned long)R.uart_iv.n, (unsigned long)R.uart_iv.min,
           (unsigned long)R.uart_iv.max, (unsigned long long)R.uart_iv.sum, (unsigned long)ud);
    printf("\"sck\":{\"rises\":%lu,\"iv_n\":%lu,\"iv_min\":%lu,\"iv_max\":%lu,\"iv_sum\":%llu,"
           "\"iv_dev\":%lu},"
           "\"spi\":{\"words\":%lu,\"err\":%lu,\"first_bad\":%lu},",
           (unsigned long)k->sck_rises, (unsigned long)k->sck_iv.n, (unsigned long)k->sck_iv.min,
           (unsigned long)k->sck_iv.max, (unsigned long long)k->sck_iv.sum, (unsigned long)sd,
           (unsigned long)k->spi_words, (unsigned long)k->spi_err, (unsigned long)k->spi_first_bad);
    printf("\"ws\":{\"phases\":%lu,\"bits\":%lu,\"bytes\":%lu,\"byte_err\":%lu,\"partial\":%lu,"
           "\"high_bad\":%lu,\"low_bad\":%lu,\"h0_ns\":[%lu,%lu],\"h1_ns\":[%lu,%lu],"
           "\"lo_ns\":[%lu,%lu]},"
           "\"i2c\":{\"wr_ok\":%lu,\"wr_bad\":%lu,\"rd\":%lu,\"ptr\":%lu,\"finish\":%lu},"
           "\"go\":%s}\n",
           (unsigned long)R.ws_phases, (unsigned long)R.ws_bits, (unsigned long)R.ws_bytes,
           (unsigned long)R.ws_byte_err, (unsigned long)partial,
           (unsigned long)R.ws_high_bad, (unsigned long)R.ws_low_bad,
           (unsigned long)NS(R.h0_min), (unsigned long)NS(R.h0_max), (unsigned long)NS(R.h1_min),
           (unsigned long)NS(R.h1_max), (unsigned long)NS(R.lo_min), (unsigned long)NS(R.lo_max),
           (unsigned long)R.i2c_wr_ok, (unsigned long)R.i2c_wr_bad, (unsigned long)R.i2c_rd,
           (unsigned long)R.i2c_ptr, (unsigned long)R.i2c_finish, go ? "true" : "false");
}
