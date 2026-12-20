"""Copies the LED layout (#define NUM_LEDS, SegmentSize, TopLEDcount, BottomLEDcount,
ReactionLEDcount) from the sketch named on the command line into the sketch read from stdin."""
import re, sys
names = ["NUM_LEDS", "SegmentSize", "TopLEDcount", "ReactionLEDcount", "BottomLEDcount"]
ref = open(sys.argv[1]).read()
src = sys.stdin.read()
for n in names:
    v = re.search(r"^#define %s (\d+)" % n, ref, re.M).group(1)
    src = re.sub(r"^(#define %s )\d+" % n, r"\g<1>" + v, src, flags=re.M)
sys.stdout.write(src)
