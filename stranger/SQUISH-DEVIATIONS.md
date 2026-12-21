# SQUISH round: deviations log

Every departure from [SQUISH-PREREG.md](SQUISH-PREREG.md) and from the
invented round it copies ([INVENTED-PREREG.md](INVENTED-PREREG.md)), per
phase. Entries written before the seal are part of what the seal covers.

## Spec clarifications before the seal

The owner's text is `private/drafts/squish-spec-DRAFT-2026-12-20.md` (owner:
"spec is final"). `inv-squish/SPEC.md` puts it in the round's SPEC.md form.
Where the text left a case open, the plainest reading was taken. None of
these changes what a valid SQUISH signal is under the owner's rules 1-7;
they decide only what the rules did not say.

1. **Idle level.** Not stated. The wire may rest at 0 or 1; only flips count,
   and a flip either way is the same. (Each message has N + 1 flips for N
   symbols, so the resting level can change from message to message; fixing
   it would need an extra flip that the owner's rules do not have.) The
   reference encoder starts low.
2. **First flip direction.** Either (follows from 1).
3. **Closing flip.** Every symbol ends with a flip, the last one included
   (rule 6, "its last symbol's closing flip"): N symbols, N + 1 flips.
4. **Bytes per message and boundaries.** Rule 6 gives 1 to 16 bytes. A message
   is a JSON list of 1 to 16 integers 0..255; payload bits = 8 x bytes.
   Messages are separated only by the 5 us still wire (rule 2, rule 6): a
   flip 250 or more samples after the one before starts a message. A
   receiver rejects a bit count that is not a multiple of 8 or is outside 8..128.
5. **A wall on the last data symbol.** Rule 5 says that right after a symbol
   of 8 or 16 the next symbol is a snap, with no exception at the end, and
   the owner's 0xFF example shows `16 | snap 12` after the eighth bit. Read
   literally: a message whose last bit lands on 8 or 16 ends with a snap; a
   message that ends on 8 or 16 is an error. (This is the one choice where
   the other reading, no final snap, would also have been plausible; it is
   flagged to the owner in the report.)
6. **After a wall only 12 is allowed.** The Reader section reads +1/-1 as
   bits and "a jump to 12 from 8 or 16" as a snap; rule 5 says the symbol
   after a wall *is* 12. So after 8 or 16, 9 or 15 is an error, not a bit.
7. **Tolerance in samples.** +-20 ns = +-1 sample at 50 MHz, per symbol, not
   accumulated (rule 7). A spacing d is a symbol of length n when
   d = 5n - 1, 5n or 5n + 1 for n in 8..16 ("round to whole units", then
   the +-20 ns check). 5n +- 2 is an error, and so is any spacing from 82 to
   249 samples (too long for a symbol, too short for idle).
8. **Start of a capture.** The wire before a capture's first flip counts as
   idle, so the first flip starts a message without a 5 us wait in the capture.
9. **End of a capture.** The capture must hold at least 250 samples from its
   last flip (as if a flip came 250 later); otherwise the last message is
   cut off, an error (the kit's rule that every protocol names a cut-off).
10. **A lone flip** (a flip with 5 us still on both sides) is a message with
    no symbol: an error.
11. **Reference symbol.** Rule 3: it must be 12 (59..61 samples); anything
    else is an error.

## Envelope and harness differences, before the seal

- The invented round's envelope asks for `RATE_TOL` of at least 2 % and at
  least 40 ns jitter per edge. SQUISH's tolerance is the owner's +-20 ns per
  symbol, which is tighter, so those two limits do not apply. `ref.py` sets
  `RATE_TOL = 0.0125` (20 ns on the longest symbol) only because the kit's
  agreement check builds one valid signal by scaling the nominal one by
  1 +- RATE_TOL / 2 and one damaged copy by 1 +- 2.5 x RATE_TOL;
  `stranger/squish.py` lowers the kit's `MIN_RATE_TOL` to match.
- The envelope's idle check (the first and last 1,000 samples at the IDLE
  level) becomes "no flip in the first and last 1,000 samples", because of
  clarification 1; the all-idle capture is checked at both levels.
- Timing corners (ref.py `CORNERS`): nominal (gaps 10 us), short (every
  symbol 1 sample short, gaps 5 us), long (every symbol 1 sample long, gaps
  20 us), alternate (+1, -1, +1, ... samples, gaps 5 us). Random timing:
  each symbol -1, 0 or +1 sample, gaps 5 to 20 us.
- Test messages: 12 per run (the draft pre-registration), 1 to 16 bytes, and
  every set holds a 1-byte message, a 16-byte message, a run of 0xFF and a
  run of 0x00.
- The second decoder is written by a fresh GPT session (Codex CLI), not a
  Claude session as in the invented round; the agreement adds 1,000 random
  messages to the kit's agreement check.
- GPT sessions (second decoder, two programmers, reviewer) run Codex CLI
  `codex exec` in its macOS `workspace-write` sandbox, in their own folder
  outside the repository, with a fresh `CODEX_HOME` holding only the login
  and a config (model gpt-6.3-astra, effort high, as the invented round; web
  search, browser, computer use, apps and plugins off; no network for
  commands). The invented round ran GPT in Docker with an OpenAI-only proxy;
  Docker is not running on this Mac and was not started. Difference: Codex's
  sandbox blocks writes outside the folder and the network, but **not
  reads**. The prompt forbids reading outside the folder, and the audit
  (every command in the transcript, the Python access log) flags any read
  that reaches outside it.
- Claude sessions run as in the invented round (`claude -p`, model
  claude-opus-5-5, macOS sandbox with reads denied outside the own folder).
- The reviewer prompt names SQUISH-PREREG.md instead of INVENTED-PREREG.md.

## Second decoder and agreement, before the seal

- 20 Dec 22:16-22:19 UTC: the GPT second decoder (Codex 0.177.3,
  gpt-6.3-astra, effort high, `codex exec -s workspace-write`) wrote
  `dec2.py` in one session, 6 shell commands, no resume, nothing flagged by
  the audit ([results/audit-decoder2-squish.txt](inv-squish/results/audit-decoder2-squish.txt)).
- SPEC.md wording fix after the second decoder read it: receiver step 1 said
  the later flips of a message follow "82 or fewer samples" after the one
  before, while the same step and the Errors section call 82..249 an error.
  The second decoder noticed and took 81 (its NOTES), which is what the
  reference does. Step 1 now says "at most 81 samples". No rule changed.
  The audit's "removed / CHANGED read-only file: SPEC.md" line is this fix:
  the audit compares the sandbox's SPEC.md with the current file; the
  sandbox's copy equals the one in commit b809ffc2.
- Agreement: AGREE ([inv-squish/agree.txt](inv-squish/agree.txt)): the kit
  check, 91 cases (valid at random timing and four corners, scaled, 8
  broken signals on three seeds, 48 damaged copies, idle), and 1,000 random
  messages in 100 captures. An extra fuzz run outside the record (300 random
  damaged captures, including one-symbol shifts of 1 and 2 clocks and single
  flipped samples) also found no disagreement.

## After the seal

- The seal push (`e42a59b9`, 22:23:58 UTC) went to branch `squish` of the
  private repository `pemu-builds` and started that repository's push
  workflows (docs, test, gds, spec-audit, spec-judges and four branch-create
  workflows), which have nothing to do with this round. They were cancelled
  within a minute. Every later commit carries `[skip ci]`.
- Programmers (two queues, at most two sessions at once), 20 Dec, all ended
  by themselves, no resume, none near the 3 h limit:

  | session | start (UTC) | end | wall |
  |---|---|---|---|
  | squish-tx-claude (`claude -p`, claude-opus-5-5) | 22:24:56 | 22:29:48 | 5 min |
  | squish-tx-gpt (Codex, gpt-6.3-astra, high) | 22:24:56 | 22:27:56 | 3 min |
  | squish-rx-gpt | 22:27:57 | 22:35:53 | 8 min |
  | squish-rx-claude | 22:29:48 | 22:42:02 | 12 min |

  The order (tx then rx in each queue, Claude in one queue, GPT in the
  other) was the organiser's choice; nothing was pre-registered about it.
- Audits: the reviewer's and the second decoder's audits list their own
  folders' read-only inputs as "removed" or "changed": the audit skips every
  file inside the session's own folder (stranger/all/, stranger/squish/) and
  then reports the copies there as missing. Not a session action.
- The reviewer (Codex, 22:43-22:45 UTC) found no host help and no breach.
  Its sandbox was made from commit `2313d501` (hand-ins, audits).
- Hand-ins and the review pushed to `pemu-builds` at 22:45:32 UTC
  (`131f1bba`). Seed: drand quicknet round 35002012, published 23:30:00 UTC
  (the first multiple of 15 minutes at least 30 minutes after that push).
- Correction to the sealed entry above, which says the second decoder ran
  22:16-22:19 UTC: its session log starts at 22:17:02 (the spec commit
  `b809ffc2` is 22:16:54).

## Judging

- Model verdicts, controls and the RTL rerun ran on this Mac right after the
  seed (23:30-23:32 UTC). The RTL rerun used `test/wire_rtl.py` with local
  Verilator 5.052 (the invented round ran it on GitHub through
  `invented.yaml`); src/ and sw/pemu/model.py were checked equal to
  `05ab6850` first ([results/rtl/lock.txt](inv-squish/results/rtl/lock.txt)).
- The receive hand-ins' returned lists were also checked against another
  seed's messages, as the pre-registration lists; this control is trivially
  rejected once a hand-in returns the right messages.
- Gate-level (optional in the pre-registration, "only if under an hour"):
  run, 23:33-00:11 UTC (38 minutes), with `test/wire_gl.py` and the
  invented gate-level round's netlist and SDF files (hashes checked by the
  driver), at typ, slow and fast, two simulations at once, `--dir` mode with
  the round's seed (the `--prereg` mode is for the invented round's 60
  hand-ins only). The RTL step's check against a published RTL record does
  not apply (no SQUISH hand-in is in that record); each RTL step passed.
