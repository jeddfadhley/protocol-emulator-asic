// Host build of the checker's judging logic (checker_core.h), for
// sw/tests/test_swap3_checker.py. Reads one event per line on stdin:
//   L uart sck ws    levels at arm (resets the checker)
//   U x / S x / W x  a PIO edge stamp (hex X) of UART / SCK / WS2812
//   P w              a 16-bit SPI word from spi_sniff (hex)
//   R b / Q / F      I2C target: byte received (hex), byte requested, finish
//   E                print the report (as the XIAO's 'r')
#include "checker_core.h"

int main(void) {
    char line[64];
    while (fgets(line, sizeof line, stdin)) {
        unsigned a = 0, b = 0, c = 0;
        switch (line[0]) {
        case 'L': sscanf(line + 1, "%u %u %u", &a, &b, &c); checker_reset(a, b, c); break;
        case 'U': sscanf(line + 1, "%x", &a); uart_stamp(a); break;
        case 'S': sscanf(line + 1, "%x", &a); sck_stamp(a); break;
        case 'W': sscanf(line + 1, "%x", &a); ws_stamp(a); break;
        case 'P': sscanf(line + 1, "%x", &a); spi_word(a); break;
        case 'R': sscanf(line + 1, "%x", &a); i2c_rx_byte((uint8_t)a); break;
        case 'Q': i2c_tx_byte(); break;
        case 'F': i2c_finish(); break;
        case 'E': report(200000000ul, 0, 1); break;
        }
    }
    return 0;
}
