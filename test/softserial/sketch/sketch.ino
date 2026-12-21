// Sends all 256 bytes with Arduino's own SoftwareSerial, unmodified, at the rate given by BAUD.
#include <SoftwareSerial.h>
SoftwareSerial out(10, 11);   // TX = pin 11 = PB3 on an Uno
void setup() {
  out.begin(BAUD);
  delay(5);
  for (int b = 0; b < 256; b++) { out.write((uint8_t)b); delay(3); }
  cli(); for (;;) {}
}
void loop() {}
