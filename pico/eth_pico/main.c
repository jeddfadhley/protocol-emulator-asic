/*
 * XIAO RP2040 as an independent 10BASE-T + TCP/IP station for Chronium.
 *
 * The Ethernet code is holysnippet/pico_eth (BSD-3-Clause, PIO 10BASE-T,
 * pinned in .github/workflows/eth-pico.yaml); the IP stack is lwIP from the
 * Pico SDK. This file only sets pins and addresses and runs the poll loop.
 *
 * Wiring (logic level, no magnetics):
 *   D3  = GP29 <- Chronium pin 12 (JB7)   pico_eth RX
 *   D9  = GP4  -> Chronium pin 9  (JC1)   pico_eth TX-, output inverted, so it
 *                                          carries TX+ data; idles high, no NLPs
 *   D10 = GP3  -- Chronium pin 7  (JA10)  not used: input, no pulls
 *   GP5 (pico_eth TX+, always tx_neg + 1) is not on a XIAO header.
 *
 * 192.168.7.3 / 255.255.255.0, MAC 02:58:49:41:4f:01. Answers ARP and ICMP
 * echo (lwIP). Prints its counters on the USB serial port every 2 s.
 */
#include <stdio.h>
#include <string.h>
#include "pico/stdlib.h"
#include "hardware/gpio.h"
#include "ethpio_arch.h"

#define RX_PIN 29
#define TX_NEG_PIN 4
#define UNUSED_PIN 3
#define LED_PIN 25          /* XIAO blue LED, active low */

int main(void)
{
    set_sys_clock_khz(120000, true);   /* pico_eth needs 120 or 240 MHz */
    stdio_init_all();

    gpio_init(UNUSED_PIN);
    gpio_set_dir(UNUSED_PIN, GPIO_IN);
    gpio_disable_pulls(UNUSED_PIN);
    gpio_init(LED_PIN);
    gpio_set_dir(LED_PIN, GPIO_OUT);
    gpio_put(LED_PIN, 1);

    ethpio_parameters_t cfg;
    memset(&cfg, 0, sizeof cfg);
    cfg.pioNum = 0;
    cfg.rx_pin = RX_PIN;
    cfg.tx_neg_pin = TX_NEG_PIN;
    MAC_ADDR(cfg.mac_address, 0x02, 0x58, 0x49, 0x41, 0x4f, 0x01);
    strcpy(cfg.hostname, "xiao");
    cfg.enable_dhcp_client = false;
    bool ok = eth_pio_arch_init(&cfg);
    gpio_set_outover(TX_NEG_PIN, GPIO_OVERRIDE_INVERT);

    /* eth_pio_arch_init does not apply default_ip_v4 (it passes zeroed
       globals to netif_add), so set the address here. */
    ip4_addr_t ip, mask, gw;
    IP4_ADDR(&ip, 192, 168, 7, 3);
    IP4_ADDR(&mask, 255, 255, 255, 0);
    IP4_ADDR(&gw, 0, 0, 0, 0);
    netif_set_addr(&netif, &ip, &mask, &gw);
    gpio_put(LED_PIN, ok ? 0 : 1);

    absolute_time_t next = make_timeout_time_ms(2000);
    while (true) {
        eth_pio_arch_poll();
        if (time_reached(next)) {
            next = make_timeout_time_ms(2000);
            printf("eth_pico %s ip=192.168.7.3 rx=%lu bad_fcs=%lu framing=%lu tx_bytes=%lu\n",
                   ok ? "up" : "INIT-FAILED",
                   (unsigned long)eth_pio_diag.diag_rx_raw_frames,
                   (unsigned long)eth_pio_diag.diag_rx_badcrc,
                   (unsigned long)eth_pio_diag.diag_rx_framing,
                   (unsigned long)eth_pio_diag.diag_tx_raw_bytes);
        }
    }
}
