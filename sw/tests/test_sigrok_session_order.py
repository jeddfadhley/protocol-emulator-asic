"""The stand-in for libsigrokdecode (pemu/sigrok.py) must call a decoder's
metadata() before its start(), as sigrok-cli does: it sets the samplerate
(srd_session_metadata_set, session.c) and only then starts the session
(srd_session_start -> srd_inst_start, instance.c), both recursing into the
stacked decoders. Until 2026-12-07 the stand-in called start() first, and
the SWIM decoder, which reads self.samplerate in start(), crashed (stranger
test 1, swim)."""

from pemu import sigrok


def _recording_decoders(monkeypatch, calls):
    class Base(sigrok.Decoder):
        channels = ({"id": "d", "name": "D", "desc": ""},)
        annotations = (("bit", "Bit"),)

        def metadata(self, key, value):
            calls.append(("base", "metadata", key, value))
            self.samplerate = value

        def start(self):
            calls.append(("base", "start", self.samplerate))
            self.out_ann = self.register(sigrok.OUTPUT_ANN)
            self.out_py = self.register(sigrok.OUTPUT_PYTHON)

        def decode(self):
            while True:
                self.wait({0: "r"})
                self.put(self.samplenum, self.samplenum, self.out_py, "edge")

    class Upper(sigrok.Decoder):
        annotations = (("edge", "Edge"),)

        def metadata(self, key, value):
            calls.append(("upper", "metadata", key, value))
            self.samplerate = value

        def start(self):
            calls.append(("upper", "start", self.samplerate))
            self.out_ann = self.register(sigrok.OUTPUT_ANN)

        def decode(self, ss, es, data):
            self.put(ss, es, self.out_ann, [0, [data]])

    monkeypatch.setattr(sigrok, "_load", {"base": Base, "upper": Upper}.__getitem__)


def test_metadata_before_start_including_stacked(monkeypatch):
    calls = []
    _recording_decoders(monkeypatch, calls)
    res = sigrok.decode("base", [0, 1, 0, 1], {"d": 0}, 50e6, stack=[("upper", {})])
    assert calls == [
        ("base", "metadata", sigrok.SRD_CONF_SAMPLERATE, 50_000_000),
        ("upper", "metadata", sigrok.SRD_CONF_SAMPLERATE, 50_000_000),
        ("base", "start", 50_000_000),
        ("upper", "start", 50_000_000),
    ]
    assert sigrok.texts(res, "edge") == ["edge", "edge"]


def test_no_samplerate_no_metadata(monkeypatch):
    calls = []
    _recording_decoders(monkeypatch, calls)

    def start(self):                      # without metadata() there is no samplerate
        calls.append(("base", "start", getattr(self, "samplerate", None)))
        self.out_ann = self.register(sigrok.OUTPUT_ANN)
        self.out_py = self.register(sigrok.OUTPUT_PYTHON)
    base = sigrok._load("base")
    monkeypatch.setattr(base, "start", start)
    sigrok.decode("base", [0, 1], {"d": 0}, 0)
    assert calls == [("base", "start", None)]


def test_swim_decoder_starts():
    """The real SWIM decoder (pinned commit) reads the samplerate in start()."""
    # an idle line: no annotations, and above all no exception
    assert sigrok.decode("swim", [1] * 1000, {"swim": 0}, 50e6) == []
