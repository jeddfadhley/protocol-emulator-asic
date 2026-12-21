"""Nominal Shingle Ring test sender. Times are in 20 ns samples."""

IDLE = 3
PERIOD = 7300
EXAMPLE = [1, 2, 12, 7]
EDGES_US = [
    [0, 4, 8, 24, 28, 36, 44, 56, 76, 80],
    [22, 30, 34, 50, 66, 70, 82, 86, 90, 102],
]


def send(message):
    samples = [IDLE] * PERIOD
    for i, x in enumerate(message):
        y = message[(i + 1) % 4]
        bits = '0' + f'{x:04b}'[::-1] + f'{y:04b}'[::-1] + '1'
        mask = 1 << (i % 2)
        for j, level in enumerate(bits):
            if level == '0':
                t = 1100 * i + 200 * j
                for k in range(t, t + 200):
                    samples[k] -= mask
    return samples
