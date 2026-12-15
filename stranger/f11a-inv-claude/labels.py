"""Print the address of each label of a .pasm file (dev helper)."""
import re
import sys

n = 0
for ln in open(sys.argv[1]):
    t = re.split(r';|//', ln)[0].strip()
    if not t or t.startswith('.'):
        continue
    m = re.match(r'^(\w+):\s*(.*)$', t)
    if m:
        print(n, m.group(1))
        t = m.group(2)
        if not t:
            continue
    n += 2 if t.split()[0] == 'ljmp' else 1
print('total', n)
