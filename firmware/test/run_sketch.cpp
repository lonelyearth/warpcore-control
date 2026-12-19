// Runs a sketch on the PC: feeds the commands given on the command line, records frames
// and prints them, plus everything the sketch wrote to Serial, to stdout.
// Usage: run_sketch FRAMES [MS:COMMAND ...]   e.g.  run_sketch 3000 500:<5,,,,>
// Time is simulated: every frame drawn takes 1 ms, and so does a loop() that draws nothing.
// The run stops after FRAMES frames, or after 20 * FRAMES ms while the core is dark.
#include "Arduino.h"
unsigned long fakeMillis = 0;
FakeSerial Serial;
FakeFastLED FastLED;
#include SKETCH

int main(int argc, char **argv) {
  size_t limit = atoi(argv[1]);
  std::vector<std::pair<size_t, std::string>> cmds;
  for (int i = 2; i < argc; i++) { char *c = strchr(argv[i], ':'); cmds.push_back({(size_t)atol(argv[i]), c + 1}); }
  setup();
  size_t next = 0;
  while (FastLED.frames.size() < limit && fakeMillis < 20 * limit) {
    while (next < cmds.size() && fakeMillis >= cmds[next].first) Serial.feed(cmds[next++].second.c_str());
    size_t before = FastLED.frames.size();
    loop();
    if (FastLED.frames.size() == before) fakeMillis++;  // nothing drawn: let time pass
  }
  for (size_t f = 0; f < FastLED.frames.size() && f < limit; f++) {
    printf("%zu b%d", f, FastLED.frames[f].brightness);
    for (auto &l : FastLED.frames[f].leds) printf(" %d.%d.%d", l.r, l.g, l.b);
    printf("\n");
  }
  printf("--- serial ---\n%s", Serial.out.c_str());
}
