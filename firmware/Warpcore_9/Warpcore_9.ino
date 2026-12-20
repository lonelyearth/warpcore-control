/*
 * Warpcore v9.1
 *
 * Drives the LED strip of a 3D-printed warp core replica and takes commands over the
 * serial port, which an HM-10 BLE module bridges to Bluetooth Low Energy.
 *
 * Power-up behaviour is the same as v8: the core starts lit, in the Standard pattern,
 * with the default warp factor, hue, saturation and brightness below. Nothing is
 * remembered between power cycles.
 *
 * Commands (see docs/protocol.md for the full description):
 *   <2,160,255,160,1>   Warp, Hue, Saturation, Brightness, Pattern (the v8 format).
 *                       Empty fields keep their value: <5,,,,> only changes the warp factor.
 *                       An optional sixth field sets power: <2,160,255,160,1,0>
 *   <W5>  warp factor 1-9        <H96>  hue 0-255         <S255> saturation 0-255
 *   <B160> brightness 1-255 (0 = power off)               <M3>   pattern 1-8
 *   <P0> / <P1> power off/on     <T>    toggle power      <Q>    report status
 *   <D>   restore defaults       <V0>/<V1> verbose replies off/on
 *   ?     help and current settings (outside a command)
 *
 * After every command the core answers with one status line:
 *   =Power,Warp,Hue,Saturation,Brightness,Pattern      e.g. =1,2,160,255,160,1
 */
#include <FastLED.h>

#define FirmwareVersion "9.1"

// Which LED strip? Keep exactly one of these.
#define STRIP_WS2812B		// three wires: 5V, GND, data (the strip in this core)
//#define STRIP_WS2801		// four wires: 5V, GND, data, clock

#define DATA_PIN 3
#define CLOCK_PIN 9		// WS2801 only
#define COLOR_ORDER GRB		// WS2812B strips are usually GRB; if blue shows as red or green, try RGB

// Serial speed: must match the HM-10 (AT+BAUD0 = 9600). Keep 9600 with a WS2812B strip:
// while the strip is written, interrupts are off for about 1 ms, and at higher speeds
// characters arriving in that time are lost.
#define SerialSpeed 9600

#if defined(STRIP_WS2801) == defined(STRIP_WS2812B)
#error "Define exactly one of STRIP_WS2812B and STRIP_WS2801"
#endif

// FastLED 3.10.4 to 3.10.10 (at least) drive WS2801 strips on AVR boards through the
// hardware SPI pins 11 and 13, whatever pins are given: the strip on pins 3 and 9 stays dark
// and the board LED on pin 13 lights up. 3.10.3 and older use pins 3 and 9 as they should.
#if defined(STRIP_WS2801) && defined(__AVR__) && FASTLED_VERSION >= 3010004
#error "This FastLED version does not drive a WS2801 strip on pins 3/9. In Library Manager, install FastLED 3.10.3."
#endif

#define BoardLedPin 13		// the board's "L" LED: held off, so it does not glow on a floating pin

// How many LEDs in your strip?
#define NUM_LEDS 72		// Total number of LEDs

// How are the LEDs distributed? (counted on this core with firmware/LedRuler: the strip
// runs from the top down, ten LEDs per ring, four rings above the chamber, three below;
// the chamber gets the LED on either side of its two, as its section is a full ring tall)
#define SegmentSize 10		// How many LEDs in each "Magnetic Constrictor" segment
#define TopLEDcount 39		// LEDs above the "Reaction Chamber"
#define ReactionLEDcount 4	// LEDs inside the "Reaction Chamber"
#define BottomLEDcount 29	// LEDs below the "Reaction Chamber"

// Default Settings (used at every power-up)
#define DefaultWarpFactor 2	// 1-9
#define DefaultMainHue 160	// 0-255	0=Red 32=Orange 64=Yellow 96=Green 128=Aqua 160=Blue 192=Purple 224=Pink 255=Red
#define DefaultSaturation 255	// 0-255	0=White
#define DefaultBrightness 160	// 1-255
#define DefaultPattern 1	// 1-8		see the Pattern list below

// Patterns
#define PatternStandard 1	// pulses run into the reaction chamber
#define PatternBreach 2		// colour shifts towards red and the core speeds up, over and over
#define PatternRainbow 3	// hue cycles quickly
#define PatternFade 4		// hue cycles with each pulse step
#define PatternSlowFade 5	// hue cycles with each full pulse
#define PatternRedAlert 6	// red core, the whole column pulses like an alert
#define PatternEngage 7		// start-up sequence: ignition and spin-up, then Standard
#define PatternIdle 8		// core at rest: no pulses, a slow glow
#define PatternCount 8

// Internal settings
#define PulseLength (SegmentSize * 2)	// distance between two pulses
#define RateMultiplier 6		// brightness ramp step per warp factor
#define RampStart 32			// brightness a pulse starts at
#define BreachMaxRate 60		// fastest rate the Breach pattern reaches
#define WarpRampMs 15			// a warp change moves the rate one step every this many ms
#define EngageMs 4000			// how long the Engage spin-up takes
#define EngageStartRate 3		// rate the Engage spin-up starts from
#define PowerFadeMs 5			// power on/off fades the core one step every this many ms
#define IdleFrameMs 10			// the Idle pattern draws a frame every this many ms

#if TopLEDcount + ReactionLEDcount + BottomLEDcount != NUM_LEDS
#error "TopLEDcount + ReactionLEDcount + BottomLEDcount must equal NUM_LEDS"
#endif

// Settings, as set by commands
byte WarpFactor = DefaultWarpFactor;
byte Hue = DefaultMainHue;
byte Saturation = DefaultSaturation;
byte Brightness = DefaultBrightness;
byte Pattern = DefaultPattern;
bool Power = true;
bool Verbose = true;

// Animation state
byte MainHue = DefaultMainHue;		// hue of the pulses (the patterns animate it)
byte ReactorHue = DefaultMainHue;	// hue of the reaction chamber
byte Rate = RateMultiplier * DefaultWarpFactor;		// current brightness step per frame
byte TargetRate = RateMultiplier * DefaultWarpFactor;	// rate the warp ramp moves towards
unsigned int RampMs = WarpRampMs;	// time per ramp step
unsigned long LastRamp = 0;
int Value = 255;			// brightness of the pulse heads; 255 starts a new step
byte Pulse = 0;				// position of the pulses within PulseLength
byte Dimmer = 255;			// power fade: 0 = dark, 255 = full
byte DimTarget = 255;
unsigned long LastDim = 0;
unsigned long LastIdleFrame = 0;
bool Dark = false;			// fully off: nothing is drawn
bool Engaging = false;

// Serial input
const byte numChars = 21;
char receivedChars[numChars];
bool newData = false;

CRGB LEDarray[NUM_LEDS];

void setup() {
	pinMode(BoardLedPin, OUTPUT);
	digitalWrite(BoardLedPin, LOW);
	delay(2000); // 2 second delay for recovery
	Serial.begin(SerialSpeed);
#ifdef STRIP_WS2812B
	FastLED.addLeds<WS2812B, DATA_PIN, COLOR_ORDER>(LEDarray, NUM_LEDS);
#else
	FastLED.addLeds<WS2801, DATA_PIN, CLOCK_PIN, RGB>(LEDarray, NUM_LEDS);
#endif
//	FastLED.setCorrection(Typical8mmPixel);	// (255, 224, 140)
//	FastLED.setCorrection(TypicalSMD5050);	// (255, 176, 240)
	FastLED.setCorrection(CRGB(255, 200, 245));
	FastLED.setMaxPowerInVoltsAndMilliamps(5, 1000);
	FastLED.setBrightness(Brightness);
	PrintInfo();
}

void loop() {
	receiveSerialData();
	if (newData) {
		handleCommand(receivedChars);
		newData = false;
	}
	updateRamps();
	if (Dark) return;

	if (Pattern == PatternIdle) {
		idleFrame();
	} else {
		chaseFrame();
	}
}

// ---------------------------------------------------------------- animation

/*
 * One frame of the chase. A "step" ramps the pulse heads from RampStart up to 255 by Rate
 * per frame while every LED fades by Rate/2, which leaves a trail behind each pulse; then
 * the pulses move one LED closer to the reaction chamber. This is the v8 animation, drawn
 * one frame per loop() so that commands are handled between frames.
 */
void chaseFrame() {
	if (Value >= 255) {
		nextStep();
		Value = RampStart;
	}
	if (Pattern == PatternRainbow) {
		MainHue++;
		ReactorHue++;
	}

	byte hue = MainHue;
	byte reactor = ReactorHue;
	byte saturation = Saturation;
	if (Pattern == PatternRedAlert) {
		hue = HUE_RED;
		reactor = HUE_RED;
		saturation = 255;
	}

	// Pulse heads: every PulseLength LEDs on both sides, d counted from the chamber outwards.
	// As Pulse grows, the heads move towards the chamber.
	for (byte d = PulseLength - 1 - Pulse; d < TopLEDcount; d += PulseLength) {
		LEDarray[TopLEDcount - 1 - d] = CHSV(hue, saturation, Value);
	}
	for (byte d = PulseLength - 1 - Pulse; d < BottomLEDcount; d += PulseLength) {
		LEDarray[TopLEDcount + ReactionLEDcount + d] = CHSV(hue, saturation, Value);
	}
	// Keep reaction chamber at full brightness even though we chase the leds right through it
	for (byte r = 0; r < ReactionLEDcount; r++) {
		LEDarray[TopLEDcount + r] = CHSV(reactor, saturation, 255);
	}
	fadeToBlackBy(LEDarray, NUM_LEDS, Rate / 2);	// Dim all LEDs by Rate/2

	byte level = 255;
	if (Pattern == PatternRedAlert) {
		level = beatsin8(60, 60, 255);	// once a second, like the alert lights
	}
	show(level);
	Value += Rate;
}

// Called before each step of the chase: moves the pulses and runs the per-step pattern logic.
void nextStep() {
	if (Pattern == PatternBreach) {
		breachStep();
	} else if (Pattern == PatternStandard) {
		ReactorHue = MainHue;
	}
	if (Pulse >= PulseLength - 1) {
		Pulse = 0;
		if (Pattern == PatternSlowFade) {
			MainHue++;
			ReactorHue++;
		}
	} else {
		Pulse++;
	}
	if (Pattern == PatternFade) {
		MainHue++;
		ReactorHue++;
	}
}

/*
 * Breach: the reaction chamber shifts from the set hue towards red (255) first, the
 * pulses follow once the chamber is halfway, and the further the chamber runs ahead
 * the faster the core pulses. When both reach red, it starts again.
 */
void breachStep() {
	int base = Hue;
	int diff = 255 - base;
	int transition = base + diff / 2;
	int divisor = max(1, diff / 9);
	if (ReactorHue < 255) {
		ReactorHue++;
	}
	if (ReactorHue > transition && MainHue < 255) {
		MainHue++;
	}
	if (ReactorHue >= 255 && MainHue >= 255) {
		MainHue = base;
		ReactorHue = min(255, base + 1);
	}
	int rate = ((ReactorHue - MainHue) / divisor + 1) * RateMultiplier;
	Rate = constrain(rate, RateMultiplier, BreachMaxRate);
	TargetRate = Rate;
}

// Idle: no pulses, the constrictors glow and breathe slowly, the chamber a little brighter.
void idleFrame() {
	unsigned long now = millis();
	if (now - LastIdleFrame < IdleFrameMs) return;
	LastIdleFrame = now;
	byte glow = beatsin8(10, 20, 90);
	for (byte i = 0; i < NUM_LEDS; i++) {
		LEDarray[i] = CHSV(MainHue, Saturation, glow);
	}
	for (byte r = 0; r < ReactionLEDcount; r++) {
		LEDarray[TopLEDcount + r] = CHSV(MainHue, Saturation, beatsin8(10, 110, 200));
	}
	show(255);
}

void show(byte level) {
	FastLED.setBrightness(scale8(scale8(Brightness, Dimmer), level));
	FastLED.show();
}

// Moves the rate towards the warp factor and the dimmer towards on or off.
void updateRamps() {
	unsigned long now = millis();
	if (Rate != TargetRate && now - LastRamp >= RampMs) {
		LastRamp = now;
		Rate += (TargetRate > Rate) ? 1 : -1;
	}
	if (Engaging && Rate == TargetRate) {
		Engaging = false;
		RampMs = WarpRampMs;
	}
	if (Dimmer != DimTarget && now - LastDim >= PowerFadeMs) {
		LastDim = now;
		Dimmer += (DimTarget > Dimmer) ? 1 : -1;
		if (Dimmer == 0 && !Power) {
			FastLED.clear(true);
			Dark = true;
		}
	}
}

// Spin-up: the core fades in and the pulses accelerate from slow to the set warp factor.
void startEngage() {
	Dark = false;
	Engaging = true;
	Dimmer = 0;
	DimTarget = 255;
	Rate = EngageStartRate;
	TargetRate = RateMultiplier * WarpFactor;
	RampMs = EngageMs / max(1, TargetRate - Rate);
	MainHue = Hue;
	ReactorHue = Hue;
	Value = 255;
}

// ---------------------------------------------------------------- settings

void applyWarp(int v) {
	if (v < 1 || v > 9) return rangeError(F("Warp"));
	WarpFactor = v;
	if (Pattern != PatternBreach) TargetRate = RateMultiplier * WarpFactor;
	if (Verbose) { Serial.print(F("Warp Factor Set To ")); Serial.println(v); }
}

void applyHue(int v) {
	if (v < 0 || v > 255) return rangeError(F("Hue"));
	Hue = v;
	MainHue = v;
	ReactorHue = v;
	if (Verbose) { Serial.print(F("Color Hue Set To ")); Serial.println(v); }
}

void applySaturation(int v) {
	if (v < 0 || v > 255) return rangeError(F("Saturation"));
	Saturation = v;
	if (Verbose) { Serial.print(F("Color Saturation Set To ")); Serial.println(v); }
}

void applyBrightness(int v) {
	if (v == 0) return applyPower(0);
	if (v < 0 || v > 255) return rangeError(F("Brightness"));
	Brightness = v;
	if (Verbose) { Serial.print(F("Brightness Set To ")); Serial.println(v); }
}

void applyPattern(int v) {
	if (v < 1 || v > PatternCount) return rangeError(F("Pattern"));
	if (v == PatternEngage) {
		Pattern = PatternStandard;
		Power = true;
		startEngage();
	} else {
		Pattern = v;
		MainHue = Hue;		// patterns that animate the hue start again from the set hue
		ReactorHue = Hue;
		if (Pattern != PatternBreach) TargetRate = RateMultiplier * WarpFactor;
	}
	if (Verbose) { Serial.print(F("Color Pattern Set To ")); Serial.println(v); }
}

void applyPower(int v) {
	if (v < 0 || v > 1) return rangeError(F("Power"));
	if (v == 1 && !Power) {
		Power = true;
		startEngage();
	} else if (v == 0 && Power) {
		Power = false;
		DimTarget = 0;
	}
	if (Verbose) Serial.println(v ? F("Power On") : F("Power Off"));
}

void restoreDefaults() {
	applyPattern(DefaultPattern);
	applyWarp(DefaultWarpFactor);
	applyHue(DefaultMainHue);
	applySaturation(DefaultSaturation);
	applyBrightness(DefaultBrightness);
	if (!Power) applyPower(1);
}

void rangeError(const __FlashStringHelper *name) {
	Serial.print(F("ERR "));
	Serial.print(name);
	Serial.println(F(" out of range"));
}

// ---------------------------------------------------------------- serial input

/*
 * Reads characters between '<' and '>' into receivedChars. A '?' outside a command
 * prints the help. A '<' inside a command starts it again, so a broken command is dropped.
 */
void receiveSerialData() {
	static bool recvInProgress = false;
	static byte ndx = 0;

	while (Serial.available() > 0 && !newData) {
		char rc = Serial.read();
		if (rc == '<') {
			recvInProgress = true;
			ndx = 0;
		} else if (!recvInProgress) {
			if (rc == '?') PrintInfo();
		} else if (rc == '>') {
			receivedChars[ndx] = '\0';
			recvInProgress = false;
			newData = true;
		} else if (ndx < numChars - 1) {
			receivedChars[ndx++] = rc;
		}
	}
}

/*
 * Reads a number at p, skipping spaces. Returns 1 and sets out when there is one,
 * 0 for an empty field, -1 when the field holds something else.
 */
int8_t readNumber(const char *&p, int &out) {
	while (*p == ' ') p++;
	if (*p < '0' || *p > '9') {
		return (*p == ',' || *p == '\0') ? 0 : -1;
	}
	long n = 0;
	while (*p >= '0' && *p <= '9') {
		if (n < 10000) n = n * 10 + (*p - '0');
		p++;
	}
	while (*p == ' ') p++;
	out = n;
	return 1;
}

void handleCommand(const char *s) {
	while (*s == ' ') s++;
	char c = *s;
	if (c >= 'a' && c <= 'z') c -= 'a' - 'A';
	if (c == '?') return PrintInfo();

	if (c >= 'A' && c <= 'Z') {
		const char *p = s + 1;
		int v = 0;
		int8_t has = readNumber(p, v);
		if (has < 0 || *p != '\0') return syntaxError();
		switch (c) {
			case 'W': if (has) applyWarp(v); else return syntaxError(); break;
			case 'H': if (has) applyHue(v); else return syntaxError(); break;
			case 'S': if (has) applySaturation(v); else return syntaxError(); break;
			case 'B': if (has) applyBrightness(v); else return syntaxError(); break;
			case 'M': if (has) applyPattern(v); else return syntaxError(); break;
			case 'P': if (has) applyPower(v); else return syntaxError(); break;
			case 'T': applyPower(Power ? 0 : 1); break;
			case 'D': restoreDefaults(); break;
			case 'V': Verbose = has ? (v != 0) : true; break;
			case 'Q': break;
			case 'I': PrintInfo(); return;
			default: return syntaxError();
		}
		printStatus();
		return;
	}

	// The v8 format: <Warp, Hue, Saturation, Brightness, Pattern[, Power]>
	int values[6];
	int8_t has[6] = {0, 0, 0, 0, 0, 0};
	const char *p = s;
	for (byte i = 0; i < 6; i++) {
		has[i] = readNumber(p, values[i]);
		if (has[i] < 0) return syntaxError();
		if (*p == ',') {
			p++;
		} else if (*p == '\0') {
			break;
		} else {
			return syntaxError();
		}
	}
	if (*p != '\0') return syntaxError();

	// Pattern and power first, so that the other values apply to the new pattern
	if (has[5]) applyPower(values[5]);
	if (has[4] && values[4] != Pattern) applyPattern(values[4]);
	if (has[0] && values[0] != WarpFactor) applyWarp(values[0]);
	if (has[1] && values[1] != Hue) applyHue(values[1]);
	if (has[2] && values[2] != Saturation) applySaturation(values[2]);
	if (has[3] && values[3] != Brightness) applyBrightness(values[3]);
	printStatus();
}

void syntaxError() {
	Serial.println(F("ERR unknown command, send ? for help"));
	printStatus();
}

// ---------------------------------------------------------------- output

// One line a program can read: =Power,Warp,Hue,Saturation,Brightness,Pattern
void printStatus() {
	Serial.print('=');
	Serial.print(Power ? 1 : 0);
	Serial.print(',');
	Serial.print(WarpFactor);
	Serial.print(',');
	Serial.print(Hue);
	Serial.print(',');
	Serial.print(Saturation);
	Serial.print(',');
	Serial.print(Brightness);
	Serial.print(',');
	Serial.println(Pattern);
}

void PrintInfo() {
	Serial.println(F("******** Warpcore v" FirmwareVersion " ********"));
	Serial.println(F("<Warp,Hue,Saturation,Brightness,Pattern> e.g. <2,160,255,160,1>"));
	Serial.println(F("Empty fields keep their value: <5,,,,>"));
	Serial.println(F("<W1-9> <H0-255> <S0-255> <B0-255> <M1-8>"));
	Serial.println(F("<P0/1> power <T> toggle <Q> status <D> defaults <V0/1> verbose"));
	Serial.println(F("Hue 0=Red 32=Orange 64=Yellow 96=Green 128=Aqua 160=Blue 192=Purple 224=Pink"));
	Serial.println(F("Pattern 1=Standard 2=Breach 3=Rainbow 4=Fade 5=Slow Fade 6=Red Alert 7=Engage 8=Idle"));
	Serial.println(F("** Current Settings **"));
	Serial.print(F(" <"));
	Serial.print(WarpFactor);
	Serial.print(F(", "));
	Serial.print(Hue);
	Serial.print(F(", "));
	Serial.print(Saturation);
	Serial.print(F(", "));
	Serial.print(Brightness);
	Serial.print(F(", "));
	Serial.print(Pattern);
	Serial.println(F(">"));
	printStatus();
}
