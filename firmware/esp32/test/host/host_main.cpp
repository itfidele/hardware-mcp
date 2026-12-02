// Desktop harness: runs the real firmware loop with Serial on stdin/stdout.
#include "Arduino.h"

int g_pins[64] = {0};
HostSerial Serial;

void setup();
void loop();

int main() {
  g_pins[BUTTON_PIN] = HIGH;  // button released (active-low)
  setup();
  while (!Serial.eof) loop();
  return 0;
}
