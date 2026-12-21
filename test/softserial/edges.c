// Runs an Uno ELF in simavr and prints "cycle level" for every change of PB3.
#include <stdio.h>
#include <stdlib.h>
#include <simavr/sim_avr.h>
#include <simavr/sim_elf.h>
#include <simavr/avr_ioport.h>
static avr_t *avr; static int last = -1;
static void hook(struct avr_irq_t *i, uint32_t v, void *p) { (void)i; (void)p;
  if ((int)v != last) { printf("%llu %u\n", (unsigned long long)avr->cycle, v); last = (int)v; } }
int main(int c, char **a) {
  elf_firmware_t f = {{0}};
  if (c < 2 || elf_read_firmware(a[1], &f)) return 2;
  avr = avr_make_mcu_by_name("atmega328p"); if (!avr) return 3;
  avr_init(avr); avr->frequency = 16000000; avr_load_firmware(avr, &f);
  avr_irq_register_notify(avr_io_getirq(avr, AVR_IOCTL_IOPORT_GETIRQ('B'), 3), hook, 0);
  while (avr->cycle < 16000000ULL * 3) { int s = avr_run(avr); if (s == cpu_Done || s == cpu_Crashed) break; }
  return 0; }
