"""wu-pico.svg and its phone twin: who does each job in a message, on a Raspberry Pi Pico and on Chronium.

Run from anywhere: python3 docs/figures/make_pico_figure.py
The facts are the comparison in docs/programming.md (Appendix: Chronium compared with RP2040 PIO and TI PRU).
One row per job, one colour for "the pin program does it" (owner, 19 Dec: the two filled cards were hard on the eyes).
"""
from make_v5_figures import Svg

AMBER, DARK, TEXT, DIM, RULE = "#FFAA55", "#100D12", "#E9E7EC", "#B9B2CA", "#5B5470"
JOBS = [(("Send the bits",), True), (("Work out", "the checksum"), False), (("Give up on a", "missing reply"), False)]


def figure(phone=False):
    wd, x0, cols, cw, rh, gap, size = (360, 8, (128, 248), 104, 58, 10, 15) if phone else (800, 24, (304, 548), 228, 54, 12, 18)
    top = 50
    s = Svg(top + 3 * (rh + gap) + 6, "Who does each job in a message",
            "Three jobs. Sending the bits: the pin program does it on both chips. Working out the checksum and giving up on a missing "
            "reply: often the processor on a Raspberry Pi Pico, the pin program on Chronium.", W=wd)

    def lines(x, mid, words, fill, bold=False, px=size):
        step = px * 1.25
        for i, w in enumerate(words):
            y = mid + (i - (len(words) - 1) / 2) * step + px * 0.35
            s.o.append(f'<text x="{x}" y="{y:.1f}" font-size="{px}" style="fill:{fill}"{" font-weight=\'700\'" if bold else ""}>{w}</text>')

    for x, name in zip(cols, ("PICO", "CHRONIUM")):
        s.o.append(f'<text x="{x}" y="32" font-family="\'Chronium Pixel\',monospace" font-size="{16 if phone else 19}" style="fill:{TEXT}" letter-spacing="1">{name}</text>')
    for n, (job, pico) in enumerate(JOBS):
        y = top + n * (rh + gap)
        lines(x0, y + rh / 2, job if phone else (" ".join(job),), TEXT)
        for x, own in zip(cols, (pico, True)):
            s.o.append(f'<rect x="{x}" y="{y}" width="{cw}" height="{rh}" ' + (f'fill="{AMBER}"/>' if own else f'fill="none" stroke="{RULE}" stroke-width="2"/>'))
            words = ("Pin", "program") if own else ("Often the", "processor")
            lines(x + (10 if phone else 18), y + rh / 2, words if phone else (" ".join(words),), DARK if own else DIM, own)
    s.save("wu-pico-phone.svg" if phone else "wu-pico.svg")


if __name__ == "__main__":
    figure()
    figure(phone=True)
