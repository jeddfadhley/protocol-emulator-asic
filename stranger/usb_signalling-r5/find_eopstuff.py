"""Find DATA packets whose last bit before EOP is the sixth 1 (stuff before EOP)."""
import itertools
import json
import sys

from check import crc16_usb


def wire_bits(pid, data):
    by = [0x80, pid | (~pid & 0xF) << 4] + data
    if pid & 3 == 3:
        c = crc16_usb(data)
        by += [c & 0xFF, c >> 8]
    return [b >> j & 1 for b in by for j in range(8)]


def ends_with_stuff(bits):
    ones = 0
    for k, b in enumerate(bits[7:]):   # count from the SYNC's last 1
        ones = ones + 1 if b else 0
        if ones == 6:
            if k == len(bits) - 8:
                return True
            ones = 0
    return False


found = []
for pid in (0x3, 0xB):
    for a in range(256):
        if ends_with_stuff(wire_bits(pid, [a])):
            found.append({"pid": pid, "data": [a]})
    for a, b in itertools.product(range(256), repeat=2):
        if len(found) > 6:
            break
        if ends_with_stuff(wire_bits(pid, [a, b])):
            found.append({"pid": pid, "data": [a, b]})
print(found)
json.dump([{"msg": m, "bits": 4 + 8 * len(m["data"])} for m in found], open(sys.argv[1], "w"))
