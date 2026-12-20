// Minimal host-side stand-ins for Arduino and FastLED, enough to run the warp core
// sketches on a PC and record every frame they draw. Not a real LED renderer: CHSV is
// stored as-is in the three channels, which is enough to compare two sketches.
#pragma once
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>
#include <deque>
#include <algorithm>
typedef uint8_t byte;
typedef bool boolean;
class __FlashStringHelper;
#define F(s) (reinterpret_cast<const __FlashStringHelper *>(s))
using std::min; using std::max;
template <class T, class L, class H> T constrain(T v, L lo, H hi) { return v < lo ? lo : (v > hi ? hi : v); }

extern unsigned long fakeMillis;
inline unsigned long millis() { return fakeMillis; }
inline void delay(unsigned long) {}

struct FakeSerial {
  std::deque<char> in; std::string out;
  void begin(long) {}
  int available() { return in.size(); }
  int read() { char c = in.front(); in.pop_front(); return c; }
  void feed(const char *s) { while (*s) in.push_back(*s++); }
  void print(const __FlashStringHelper *s) { out += reinterpret_cast<const char *>(s); }
  void print(const char *s) { out += s; }
  void print(char c) { out += c; }
  void print(int v) { out += std::to_string(v); }
  void print(byte v) { out += std::to_string(v); }
  template <class T> void println(T v) { print(v); out += "\r\n"; }
  void println() { out += "\r\n"; }
};
extern FakeSerial Serial;

struct CHSV { uint8_t h, s, v; CHSV(uint8_t h, uint8_t s, uint8_t v) : h(h), s(s), v(v) {} };
struct CRGB {
  uint8_t r = 0, g = 0, b = 0;
  CRGB() {}
  CRGB(uint8_t r, uint8_t g, uint8_t b) : r(r), g(g), b(b) {}
  CRGB(const CHSV &c) : r(c.h), g(c.s), b(c.v) {}
  bool operator==(const CRGB &o) const { return r == o.r && g == o.g && b == o.b; }
};
inline uint8_t scale8(uint8_t i, uint8_t s) { return ((uint16_t)i * (1 + (uint16_t)s)) >> 8; }
inline void fadeToBlackBy(CRGB *l, int n, uint8_t by) { for (int i = 0; i < n; i++) { l[i].r = scale8(l[i].r, 255 - by); l[i].g = scale8(l[i].g, 255 - by); l[i].b = scale8(l[i].b, 255 - by); } }
inline uint8_t beatsin8(int bpm, uint8_t lo, uint8_t hi) { return lo + ((fakeMillis * bpm / 600) % (hi - lo + 1)); }
#define HUE_RED 0
enum { WS2801, WS2812B, RGB, GRB };

struct Frame { std::vector<CRGB> leds; uint8_t brightness; };
struct FakeFastLED {
  CRGB *leds = nullptr; int n = 0; uint8_t brightness = 255;
  std::vector<Frame> frames;
  template <int CHIP, int D, int C, int ORDER> void addLeds(CRGB *l, int count) { leds = l; n = count; }
  template <int CHIP, int D, int ORDER> void addLeds(CRGB *l, int count) { leds = l; n = count; }
  void setCorrection(CRGB) {}
  void setMaxPowerInVoltsAndMilliamps(int, int) {}
  void setBrightness(uint8_t b) { brightness = b; }
  void show() { frames.push_back({std::vector<CRGB>(leds, leds + n), brightness}); fakeMillis++; }
  void clear(bool) { for (int i = 0; i < n; i++) leds[i] = CRGB(); show(); }
};
extern FakeFastLED FastLED;
#define OUTPUT 1
#define LOW 0
inline void pinMode(int, int) {}
inline void digitalWrite(int, int) {}
