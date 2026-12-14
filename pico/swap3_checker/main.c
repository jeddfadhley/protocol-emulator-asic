// swap3 checker: XIAO RP2040 firmware that judges Chronium's swap3 run.
//
// Chronium (Basys 3) runs UART (engine 0), SPI (engine 1) and WS2812 or I2C
// (engine 2, swapped live). This firmware watches the pins and counts every
// deviation; the host (sw/pemu/swap3.py) arms it before the start and reads
// the report at the end, over USB CDC.
//
// Wiring (Chronium pin -> Basys 3 Pmod -> XIAO pad -> RP2040 GPIO):
//   SPI MOSI  8  JB1  D6  GP0        UART TX  12  JB7  D8   GP2
//   SPI SCK   9  JB2  D7  GP1        WS2812   13  JB8  D10  GP3
//   I2C SDA   4  JA7  D4  GP6 (I2C1 SDA, 4.7 kOhm to 3V3)
//   I2C SCL   5  JA8  D5  GP7 (I2C1 SCL, 4.7 kOhm to 3V3)
//   GND          JB5  GND
//
// Clock: 200 MHz. Edge stamps (swap3.pio, edge_stamp) are in 5 ns cycles
// and good to +0/+1 cycle (sw/tests/test_swap3_checker.py runs the PIO
// program in pemu.piosim). One PIO sample is 2 cycles (10 ns); one Chronium
// clock is 20 ns = 4 cycles.
//
// Commands (one character): i identify, a arm, r report (one JSON line).
//
// Checks:
//   UART  8N1 frames decoded from the edges at 115,741 Bd: each byte = the
//         previous + 1 (mod 128); start and stop bits right; every
//         start-to-start interval (min/max/sum kept) for the host's rule
//         "within 1 PIO sample (2 cycles) of the run's mean".
//   SCK   every rise-to-rise interval, likewise (nominal 1,040 ns).
//   SPI   MOSI at each SCK rise, 16-bit words: word n == ring[n mod 128].
//   WS2812 high widths: 0 in [220, 380] ns, 1 in [580, 1000] ns; lows
//         inside a phase in [580, 1000] ns (WS2812B V5); a low over 50 us
//         ends a phase; each phase's bytes == the RAM's high bytes from
//         word 128 on, and a phase ends on a whole byte.
//   I2C   hardware target at 0x50 holding swap3_target[]: a write's first
//         byte sets the pointer, every later byte must equal the pattern;
//         reads return the pattern.

#include "hardware/clocks.h"
#include "hardware/dma.h"
#include "hardware/i2c.h"
#include "hardware/pio.h"
#include "hardware/vreg.h"
#include "pico/i2c_slave.h"
#include "pico/multicore.h"
#include "pico/stdlib.h"

#include "checker_core.h"
#include "swap3.pio.h"

#define SYS_KHZ 200000u

enum { GP_MOSI = 0, GP_SCK = 1, GP_UART = 2, GP_WS = 3, GP_SDA = 6, GP_SCL = 7 };
enum { SM_UART = 0, SM_SCK = 1, SM_WS = 2, SM_SPI = 3 };

// ---------------------------------------------------------------- DMA rings
#define RING_UART_BITS 12              // 4 KB
#define RING_SCK_BITS 15               // 32 KB: ~4 ms of SCK edges
#define RING_WS_BITS 14
#define RING_SPI_BITS 12
static uint32_t ring_uart[1 << (RING_UART_BITS - 2)] __attribute__((aligned(1 << RING_UART_BITS)));
static uint32_t ring_sck[1 << (RING_SCK_BITS - 2)] __attribute__((aligned(1 << RING_SCK_BITS)));
static uint32_t ring_ws[1 << (RING_WS_BITS - 2)] __attribute__((aligned(1 << RING_WS_BITS)));
static uint32_t ring_spi[1 << (RING_SPI_BITS - 2)] __attribute__((aligned(1 << RING_SPI_BITS)));

typedef struct {
    int dma;
    uint32_t *buf;
    uint32_t mask;      // words - 1
    uint32_t taken;     // words consumed
    volatile int overrun;
} ring_t;

static ring_t r_uart = {.buf = ring_uart, .mask = (1u << (RING_UART_BITS - 2)) - 1};
static ring_t r_sck = {.buf = ring_sck, .mask = (1u << (RING_SCK_BITS - 2)) - 1};
static ring_t r_ws = {.buf = ring_ws, .mask = (1u << (RING_WS_BITS - 2)) - 1};
static ring_t r_spi = {.buf = ring_spi, .mask = (1u << (RING_SPI_BITS - 2)) - 1};

static inline uint32_t ring_written(ring_t *r) {
    return 0xFFFFFFFFu - dma_hw->ch[r->dma].transfer_count;
}

// Next word, or -1 if none. Flags an overrun if the DMA lapped us.
static inline int ring_get(ring_t *r, uint32_t *w) {
    uint32_t n = ring_written(r);
    if (n == r->taken) return 0;
    if (n - r->taken > r->mask) r->overrun = 1;
    *w = r->buf[r->taken & r->mask];
    r->taken++;
    return 1;
}

static volatile int armed, core1_parked;

// ---------------------------------------------------------------- core 1: SCK + SPI
static void core1_main(void) {
    uint32_t w;
    for (;;) {
        if (!armed) {
            core1_parked = 1;                  // arm() resets core 1's state only now
            continue;
        }
        core1_parked = 0;
        while (ring_get(&r_sck, &w)) sck_stamp(w);
        while (ring_get(&r_spi, &w)) spi_word(w);
    }
}

// ---------------------------------------------------------------- I2C target (IRQ)
static void i2c_handler(i2c_inst_t *i2c, i2c_slave_event_t ev) {
    switch (ev) {
    case I2C_SLAVE_RECEIVE:
        i2c_rx_byte(i2c_read_byte_raw(i2c));
        break;
    case I2C_SLAVE_REQUEST:
        i2c_write_byte_raw(i2c, i2c_tx_byte());
        break;
    case I2C_SLAVE_FINISH:
        i2c_finish();
        break;
    default:
        break;
    }
}

// ---------------------------------------------------------------- PIO + DMA
static PIO pio = pio0;
static uint off_edge, off_spi;

static void ring_dma(ring_t *r, uint sm, int bits) {
    dma_channel_config c = dma_channel_get_default_config(r->dma);
    channel_config_set_transfer_data_size(&c, DMA_SIZE_32);
    channel_config_set_read_increment(&c, false);
    channel_config_set_write_increment(&c, true);
    channel_config_set_ring(&c, true, bits);
    channel_config_set_dreq(&c, pio_get_dreq(pio, sm, false));
    dma_channel_configure(r->dma, &c, r->buf, &pio->rxf[sm], 0xFFFFFFFFu, true);
    r->taken = 0;
    r->overrun = 0;
}

static void edge_sm(uint sm, uint pin) {
    pio_sm_config c = edge_stamp_program_get_default_config(off_edge);
    sm_config_set_jmp_pin(&c, pin);
    sm_config_set_in_shift(&c, false, true, 32);
    sm_config_set_fifo_join(&c, PIO_FIFO_JOIN_RX);
    pio_sm_init(pio, sm, off_edge, &c);
    pio_sm_exec(pio, sm, pio_encode_mov_not(pio_x, pio_null));   // X = 0xFFFFFFFF
    uint entry = gpio_get(pin) ? edge_stamp_offset_hi : edge_stamp_offset_lo;
    pio_sm_exec(pio, sm, pio_encode_jmp(off_edge + entry));
}

static void arm(void) {
    armed = 0;
    core1_parked = 0;
    while (!core1_parked) tight_loop_contents();   // core 1 is back at the top of its loop
    pio_set_sm_mask_enabled(pio, 0xF, false);
    for (uint sm = 0; sm < 4; sm++) {
        pio_sm_clear_fifos(pio, sm);
        pio_sm_restart(pio, sm);
    }
    int ch[4] = {r_uart.dma, r_sck.dma, r_ws.dma, r_spi.dma};
    for (int i = 0; i < 4; i++) dma_channel_abort(ch[i]);
    checker_reset(gpio_get(GP_UART), gpio_get(GP_SCK), gpio_get(GP_WS));
    edge_sm(SM_UART, GP_UART);
    edge_sm(SM_SCK, GP_SCK);
    edge_sm(SM_WS, GP_WS);
    pio_sm_config c = spi_sniff_program_get_default_config(off_spi);
    sm_config_set_in_pins(&c, GP_MOSI);
    sm_config_set_in_shift(&c, false, true, 16);
    sm_config_set_fifo_join(&c, PIO_FIFO_JOIN_RX);
    pio_sm_init(pio, SM_SPI, off_spi, &c);
    ring_dma(&r_uart, SM_UART, RING_UART_BITS);
    ring_dma(&r_sck, SM_SCK, RING_SCK_BITS);
    ring_dma(&r_ws, SM_WS, RING_WS_BITS);
    ring_dma(&r_spi, SM_SPI, RING_SPI_BITS);
    armed = 1;
    pio_enable_sm_mask_in_sync(pio, 0xF);     // one common time base
}

int main(void) {
    vreg_set_voltage(VREG_VOLTAGE_1_15);
    sleep_ms(10);
    set_sys_clock_khz(SYS_KHZ, true);
    stdio_init_all();

    for (uint p = GP_MOSI; p <= GP_WS; p++) {
        gpio_init(p);
        gpio_set_dir(p, GPIO_IN);
        gpio_disable_pulls(p);
        pio_gpio_init(pio, p);
    }
    off_edge = pio_add_program(pio, &edge_stamp_program);
    off_spi = pio_add_program(pio, &spi_sniff_program);
    r_uart.dma = dma_claim_unused_channel(true);
    r_sck.dma = dma_claim_unused_channel(true);
    r_ws.dma = dma_claim_unused_channel(true);
    r_spi.dma = dma_claim_unused_channel(true);

    gpio_init(GP_SDA);
    gpio_init(GP_SCL);
    gpio_set_function(GP_SDA, GPIO_FUNC_I2C);
    gpio_set_function(GP_SCL, GPIO_FUNC_I2C);
    gpio_pull_up(GP_SDA);                      // the 4.7 kOhm resistors do the work
    gpio_pull_up(GP_SCL);
    i2c_init(i2c1, 400 * 1000);
    i2c_slave_init(i2c1, SWAP3_I2C_ADDR, &i2c_handler);

    multicore_launch_core1(core1_main);
    uint32_t w;
    for (;;) {
        int c = getchar_timeout_us(0);
        if (c == 'i') {
            printf("SWAP3-CHECKER 1 %lu\n", (unsigned long)clock_get_hz(clk_sys));
        } else if (c == 'a') {
            arm();
            printf("ARMED uart=%d sck=%d mosi=%d ws=%d sda=%d scl=%d\n", gpio_get(GP_UART),
                   gpio_get(GP_SCK), gpio_get(GP_MOSI), gpio_get(GP_WS), gpio_get(GP_SDA),
                   gpio_get(GP_SCL));
        } else if (c == 'r') {
            report((unsigned long)clock_get_hz(clk_sys),
                   r_uart.overrun | r_sck.overrun | r_ws.overrun | r_spi.overrun, armed);
        }
        if (!armed) continue;
        while (ring_get(&r_uart, &w)) uart_stamp(w);
        while (ring_get(&r_ws, &w)) ws_stamp(w);
    }
}
