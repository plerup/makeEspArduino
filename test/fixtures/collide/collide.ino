// A project with a source file which has the same name as a file in the core.
// Both must be compiled and linked.

#include "collide.h"

void setup() {
  Serial.begin(115200);
  Serial.println(user_wmath_test() + random(10));
}

void loop() {}
