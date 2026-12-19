"""Adds function prototypes to a sketch, as the Arduino IDE does, so g++ can build it."""
import re, sys
src = open(sys.argv[1]).read()
protos = [m.group(1) + ';' for m in re.finditer(r'^((?:void|int|int8_t|byte|bool)\s+\w+\([^)]*\))\s*\{', src, re.M)]
# prototypes go after the last #include, as the IDE puts them
i = max(src.rfind('#include'), 0); i = src.index('\n', i) + 1
sys.stdout.write(src[:i] + '\n'.join(protos) + '\n' + src[i:])
