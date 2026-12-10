// Teensy 4.0 "hands-off" for the Chronium audio bench (PJRC Audio Adaptor Rev D).
// Every Teensy pin wired to the adaptor is an input, so Chronium can drive
// the SGTL5000's MCLK, I2S and I2C lines without a fight. The LED (pin 13)
// blinks so you can see this sketch is the one running. Over USB serial it
// prints the level of each shared pin once a second (a cheap check that
// Chronium's I2C lines idle high and that nothing else drives them).
//
// Shared pins (PJRC Rev D table): 7 DIN, 8 DOUT, 18 SDA, 19 SCL, 20 LRCLK,
// 21 BCLK, 23 MCLK; also 6 MEMCS, 10 SDCS, 11 MOSI, 12 MISO, 15 VOL.
// Pin 13 is also the adaptor's SPI clock (SD card / flash only), not audio.

const int SHARED[] = {7, 8, 18, 19, 20, 21, 23, 6, 10, 11, 12, 15};
const int N = sizeof(SHARED) / sizeof(SHARED[0]);

void setup() {
  for (int i = 0; i < N; i++) pinMode(SHARED[i], INPUT);   // no pull-up, no pull-down
  pinMode(13, OUTPUT);
  Serial.begin(115200);
}

void loop() {
  static bool led = false;
  led = !led;
  digitalWrite(13, led);
  Serial.print("handsoff");
  for (int i = 0; i < N; i++) {
    Serial.print(' ');
    Serial.print(SHARED[i]);
    Serial.print('=');
    Serial.print(digitalRead(SHARED[i]));
  }
  Serial.println();
  delay(500);
}
