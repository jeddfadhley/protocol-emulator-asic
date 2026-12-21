"""Nominal Threaded Scan test sender. Times are in 20 ns samples."""

IDLE = 1
PERIOD = 12000
EXAMPLE = [[2, 17], [0, 5], [3, 63], [1, 32]]
EDGES_US = [
    [0, 8, 20, 24, 28, 36, 40, 44, 56, 60, 64, 76, 80, 88, 92, 112,
     120, 132, 136, 148, 152, 156, 160, 164, 168, 172],
]


def send_bytes(words):
    samples = []
    for word in words:
        for bit in '0' + f'{word:08b}'[::-1] + '1':
            samples.extend([int(bit)] * 200)
    return samples + [1] * 2000


def send(message):
    check = 0
    records = {}
    for (owner, value), (link, _) in zip(message, message[1:] + message[:1]):
        check ^= value
        records[owner] = value * 4 + link
    head = message[0][0]
    return send_bytes([check * 4 + head] + [records[i] for i in range(4)])
