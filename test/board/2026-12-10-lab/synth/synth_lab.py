"""Lab synth: audio_shield board midi with the volume cut and the Keystation's
Sustain button cycling the instruments (it has no pads)."""
import sys
sys.path.insert(0, "sw")
from pemu import audio_shield as A, i2s_synth as S
S.AMP = int(sys.argv[1]) if len(sys.argv) > 1 else 1000
CYCLE = ["square", "pulse", "triangle", "arp"]   # drum left out at the lab
state = {"k": 0}
orig = A.midi_to_event
def ev(msg):
    if msg.type == "control_change" and msg.control == 64 and msg.value != state.get("last"):
        state["last"] = msg.value
        state["k"] = (state["k"] + 1) % len(CYCLE)
        return ("pc", S.KINDS.index(CYCLE[state["k"]]), 0)
    return orig(msg)
A.midi_to_event = ev
sys.exit(A.main(["board", "midi", "--midi-port", "Keystation Mini 32 MK3 USB Audio Device"]))
