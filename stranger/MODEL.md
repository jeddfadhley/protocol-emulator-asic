# Model choice, recorded before the draw (2026-12-07, before 12:00 UTC)

All ten stranger agents use the same model: **Claude Opus 5.5** (`claude-opus-5-5`),
run through Claude Code (`stranger/run_agents.sh`), one fresh session per protocol.

This is deliberately **not the most capable model available**: Claude Fable 5.2 was
available on the same account and was not used. Opus 5.5 is the model the dress
rehearsal used (REHEARSAL.md), so the harness is known to work with it.

Why this matters for the result: the test asks whether someone new can program PEMU
from its manual alone. Using a strong but not top-tier model makes the result a
conservative measure of how easy PEMU is to program. A pass says more about the
manual and the chip than about the model's raw ability.

This file is not edited after the draw.
