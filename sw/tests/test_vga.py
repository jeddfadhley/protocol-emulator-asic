"""VGA: whole frames from the model, checked the way a monitor sees them."""

import asyncio

from pemu import vga
from pemu.bench import ModelBench
from pemu.scenarios import program


def test_picture_words():
    img = vga.blank()
    img[0][0] = img[31][63] = img[5][17] = 1
    words = vga.picture(img)
    assert len(words) == 128
    assert words[0] == 0x8000 and words[127] == 0x0001 and words[5 * 4 + 1] == 0x4000


def test_two_frames():
    """Two complete frames: 525 lines of 1600 clocks, 96-pixel HSYNC,
    2-line VSYNC, black in the blanking, and the picture on every line."""
    async def run():
        b = ModelBench()
        img = vga.demo_picture()
        await vga.setup(b, vga.picture(img), program("vga_sync"), program("vga_pixels"))
        mon = b.monitor(vga.VgaMonitor())
        await b.run(3 * vga.FRAME_CLOCKS - 2000)
        return img, vga.decode(mon.samples)
    img, (frames, problems) = asyncio.run(run())
    assert not problems, problems[:5]
    assert len(frames) == 2
    want = vga.expected_frame(img)
    for f in frames:
        assert f == want


def test_line_table_and_colours():
    lines = vga.sunset_lines()
    assert len(lines) == 480 and all(c & 0x88 == 0x88 for c in lines)   # syncs idle
    assert not any(c & (1 << vga.G1) for c in lines)                     # G1 is the ink's
    assert len(set(lines)) >= 9
    words = vga.line_table(lines)
    assert len(words) == 240 and words[0] == lines[0] << 8 | lines[1]
    ram = vga.ram_image(vga.picture(vga.demo_picture()), lines)
    assert len(ram) == 1024 and ram[128:368] == words and not any(ram[368:])


def test_design_files():
    """The default design file is the default demo, and bad colours are refused."""
    import os
    import pytest
    from pemu import video
    here = os.path.join(os.path.dirname(__file__), "..", "designs")
    d = video.Design.load(os.path.join(here, "sunset.json"))
    assert d.lines == vga.sunset_lines() and d.img == vga.demo_picture()
    assert d.ram()[128:368] == vga.line_table(vga.sunset_lines())
    p = video.Design.load(os.path.join(here, "plasma.json"))
    (c1, s1), (c2, s2) = p.pattern
    assert (c2, s2) == (8 * c1, 8 * s1)
    shift = sum(s1 + c1 * n for n in range(480)) % 65536
    assert abs(shift - 512) <= 16         # speed 0.5: half of one of the 64 colours a frame
    base = {"chronium_video": 1, "picture": {"text": ["HI"]}}
    for bad in ("#00AA00", "#123456", "00AA"):     # G1 is the ink; not one of the 64; malformed
        with pytest.raises(video.DesignError):
            video.Design(dict(base, background={"stops": [[0, bad], [479, "#000000"]]}))
    with pytest.raises(video.DesignError):
        video.Design({"chronium_video": 1, "picture": {"text": ["HI"]}, "pattern": {}})


def test_pattern_frames():
    """The moving pattern (vga_plasma on engines 1 and 2): two whole frames
    from the same start are exactly what vga.expected_plasma says, and they
    differ (the pattern moves)."""
    import os
    from pemu.scenarios import PROGRAMS
    hi, lo = (1, -375 & 0xFFFF), (8, -3000 & 0xFFFF)

    async def run():
        b = ModelBench()
        src = open(os.path.join(PROGRAMS, "vga_plasma.pasm")).read()
        await vga.setup_plasma(b, program("vga_sync"), src, hi, lo)
        mon = b.monitor(vga.VgaMonitor())
        await b.run(3 * vga.FRAME_CLOCKS - 2000)
        return vga.decode(mon.samples)
    frames, problems = asyncio.run(run())
    assert not problems, problems[:5]
    assert len(frames) == 2 and frames[0] != frames[1]
    for k, f in enumerate(frames):
        assert f == vga.expected_plasma(hi, lo, k + 1)
    assert len({c for row in frames[0] for c in row}) == 64


def test_design_preview_matches_model():
    """pemu.js (the fast preview through node) gives the frames the design
    files store, and the same as the model (test_two_frames, test_pattern_frames)."""
    import os
    import shutil
    import pytest
    from pemu import video
    if shutil.which("node") is None:
        pytest.skip("node is not installed")
    here = os.path.join(os.path.dirname(__file__), "..", "designs")
    for name in ("sunset", "plasma", "synthwave"):
        d = video.Design.load(os.path.join(here, name + ".json"))
        frames, rep = video.render_js(d, 2)
        assert [video.frame_hash(f) for f in frames] == d.data["check"]["sha256"]
        assert frames[0] == d.expected(0) and frames[1] == d.expected(1)


def test_scene_frame():
    """The synthwave scene (vga_scene on engine 1, writing every line's first
    pixel in the clock vga_sync writes it): one whole frame from model.py is
    what the design says (sun, stripes, road, the grid where depth + TIME
    puts it), and has the hash stored in the design file."""
    import os
    from pemu import video
    d = video.Design.load(os.path.join(os.path.dirname(__file__), "..", "designs", "synthwave.json"))
    frames = video.render_model(d, 1)
    assert frames[0] == d.expected(0)
    assert video.frame_hash(frames[0]) == d.data["check"]["sha256"][0]
