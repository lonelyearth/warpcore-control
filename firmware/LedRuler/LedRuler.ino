/*
 * LED ruler: shows where each LED of the strip sits, so the warp core's layout
 * (LEDs above the reaction chamber, in it, and below it) can be counted from a photo.
 *
 * Every LED gets the colour of its group of ten, and the first LED of each group is white:
 *
 *   LEDs   0-9   red        40-49  magenta     80-89  red again (the colours repeat
 *   LEDs  10-19  green      50-59  cyan        90-99  green      every 80 LEDs)
 *   LEDs  20-29  blue       60-69  orange      ...
 *   LEDs  30-39  yellow     70-79  purple
 *
 * LED 0 (the first on the strip) blinks white, so the start of the strip is easy to find.
 * LEDs that stay dark are past the end of the strip.
 *
 * Same wiring as the warp core firmware: WS2812B strip, data on pin 3.
 */
#include <FastLED.h>

#define DATA_PIN 3
#define COLOR_ORDER GRB
#define MAX_LEDS 150		// more than the strip can have; the rest is simply not there
#define BRIGHTNESS 60		// low, so 150 LEDs stay within the power supply

CRGB leds[MAX_LEDS];

const CRGB groupColour[8] = {
	CRGB(255, 0, 0),	// red
	CRGB(0, 255, 0),	// green
	CRGB(0, 0, 255),	// blue
	CRGB(255, 200, 0),	// yellow
	CRGB(255, 0, 255),	// magenta
	CRGB(0, 255, 255),	// cyan
	CRGB(255, 80, 0),	// orange
	CRGB(120, 0, 255),	// purple
};

void setup() {
	pinMode(13, OUTPUT);
	digitalWrite(13, LOW);
	delay(1000);
	FastLED.addLeds<WS2812B, DATA_PIN, COLOR_ORDER>(leds, MAX_LEDS);
	FastLED.setMaxPowerInVoltsAndMilliamps(5, 1000);
	FastLED.setBrightness(BRIGHTNESS);
	for (int i = 0; i < MAX_LEDS; i++) {
		leds[i] = (i % 10 == 0) ? CRGB::White : groupColour[(i / 10) % 8];
	}
}

void loop() {
	// LED 0 blinks: white for half a second, off for half a second
	leds[0] = (millis() / 500) % 2 ? CRGB::Black : CRGB::White;
	FastLED.show();
	delay(20);
}
