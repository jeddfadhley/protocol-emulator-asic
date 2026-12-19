"""wu-pico.svg and its phone twin: where each part of a message is handled, on a Raspberry Pi Pico and on Chronium.

Run from anywhere: python3 docs/figures/make_pico_figure.py
The facts are the comparison in docs/programming.md (Appendix: Chronium compared with RP2040 PIO and TI PRU).
"""
from make_v5_figures import Svg

PINK, AMBER, LILAC, YELLOW, GREEN, DARK, TEXT = "#FF7AC8", "#FFAA55", "#C9A0FF", "#FFE45C", "#7FD99A", "#100D12", "#E9E7EC"


def figure(phone=False):
    wd, cw, ch = (360, 328, 330) if phone else (800, 374, 330)
    gap = 18 if phone else 20
    height = 16 + (2 * ch + gap if phone else ch) + 16
    s = Svg(height, "Who handles the hard parts of a message",
            "Two cards. On a Raspberry Pi Pico the pin program sends the bits, and the processor often handles a checksum or a device "
            "that does not reply. On Chronium the pin program can handle all three, and its timing can be proved.", W=wd)

    def r(x, y, w, h, fill, stroke="none", op=1):
        s.o.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}" fill-opacity="{op}" stroke="{stroke}" stroke-width="2"/>')

    def words(x, y, text, size, fill, bold=False):
        s.o.append(f'<text x="{x}" y="{y}" font-size="{size}" style="fill:{fill}"{" font-weight=\'700\'" if bold else ""}>{text}</text>')

    def pixel(x, y, text, size, fill):
        s.o.append(f'<text x="{x}" y="{y}" font-family="\'Chronium Pixel\',monospace" font-size="{size}" style="fill:{fill}" letter-spacing="1">{text}</text>')

    def card(x, y, name, colour):
        r(x, y, cw, ch, DARK, colour)
        r(x, y, cw, 40, colour, colour)
        pixel(x + 14, y + 27, name, 18, DARK)

    def zone(x, y, h, name, colour):
        r(x, y, cw - 32, h, colour, colour, 0.14)
        words(x + 12, y + 22, name, 14, TEXT)

    def job(x, y, name, colour):
        r(x, y, cw - 56, 32, colour)
        words(x + 12, y + 21, name, 15, DARK, True)

    x, y = 16, 16
    card(x, y, "RASPBERRY PI PICO", PINK)
    zone(x + 16, y + 56, 78, "pin program", LILAC)
    job(x + 28, y + 90, "send the bits", LILAC)
    zone(x + 16, y + 158, 120, "processor often steps in", PINK)
    job(x + 28, y + 192, "checksum", YELLOW)
    job(x + 28, y + 234, "no reply", AMBER)
    if phone:
        y += ch + gap
    else:
        x += cw + gap
    card(x, y, "CHRONIUM", AMBER)
    zone(x + 16, y + 56, 222, "pin program", LILAC)
    job(x + 28, y + 90, "send the bits", LILAC)
    job(x + 28, y + 141, "checksum", YELLOW)
    job(x + 28, y + 192, "no reply", AMBER)
    pixel(x + 16, y + 309, "TIMING YOU CAN PROVE", 17, AMBER)
    s.save("wu-pico-phone.svg" if phone else "wu-pico.svg")


if __name__ == "__main__":
    figure()
    figure(phone=True)
