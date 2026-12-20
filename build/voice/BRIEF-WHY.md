# Job: make the Why page sound like a person

Edit `docs/judges.md` and `docs/site/play.html` in place. Together they are the page "Why Chronium?", the first
page people read. `docs/judges.md` holds the opening and the end. `docs/site/play.html` holds the interactive
steps 1 to 6, which go where `docs/judges.md` has its play passage. Readers are competition judges and curious people who have
never heard of a protocol. The page teaches one idea by letting them break and fix a tiny program.

You rewrote the next page, `docs/writeup.md`, in this voice already and the owner likes it. Match it.

A reader said of the old writing: "Try reading it out loud. Ask yourself if humans write that way." An old house rule
asked for one short idea per sentence, so it sounds like a string of flashcards, and it asks and answers too many questions.

## What good sounds like

One person who built this chip explaining it to a smart friend who doesn't know chips. First person, warm,
plain, honest about what failed. Spoken English that happens to be written down.

- Join ideas that belong together with the words people use: because, so, but, when, which, although, until.
  The connection between two facts is usually the thing the reader is missing.
- Let sentence length vary. Most should run 12 to 22 words, with a short one now and then when it earns it.
  25 words is the limit for any sentence.
- Give each paragraph one job and make it lead to the next. Say why we are moving on.
- Keep a question only where a person would really stop and wonder, or where the page asks the reader to try
  something. Two questions close together is too many.
- Say what the thing is for before saying how it works.
- If a paragraph reads like a list of notes, rewrite the whole paragraph. Don't just glue sentences with "and".
- No slogans, no drum rolls, no "not X, but Y" reveals, no grand closing lines, no groups of three for
  effect, no em dashes. No fake anecdotes: never add an event, feeling, motive or fact that isn't already here.
- Don't swap plain words for clever ones.

## Special to this page

- The reader is clicking things. Text beside a figure must stay short enough to read while playing.
- The path through the page stays: a protocol nobody had seen, then "does it keep time?", then one fault found, fixed, hidden and
  avoided. Say plainly why each step follows from the last. The turn from TURNSTILE to the UART sender in particular should feel natural.
- Keep questions that the reader answers by playing. Drop the ones that only set up our own answer.
- Keep this line word for word: "If the data picks the path, it can pick the time too."
- The owner asked for these points, so keep them: the fix is as easy as changing a 5 to a 4 and that is fine when
  you know where the fault is; a Raspberry Pi Pico could run this sender too; it is not about the clocks.

## What must not change

- Every fact, number, condition and limit keeps its meaning and strength. Never make a claim stronger, never drop a
  qualifier, never add a fact, motive, feeling or event.
- In `play.html`: every tag, attribute, id, button, label, option, heading and code line. Only change sentences between tags.
  `<b>`, `<strong>` and `<em>` may move. Do not touch any JavaScript, CSS or other file.
- In `docs/judges.md`: headings, links, images, HTML lines, comments and code stay, in the same order.
- Never say the chip is verified, fabricated or silicon-proven. Never say "first" or "only" about the tests or the invented protocols.
- Boxes and captions hold at most two short sentences. About the same length overall, or a little shorter.

## How to work

1. Read both files whole, in the order a visitor meets them, and skim `docs/writeup.md` for the voice.
2. Rewrite, then read it aloud in your head from the top, as a stranger. Fix every place you stumble, get bored or think "nobody
   talks like that". Do this at least twice.
3. Run `python3 build/voice/check_why.py`, `python3 tools/selfcheck.py`, `python3 tools/check_numbers.py` and
   `python3 docs/site/build_site.py build/voice/site`. All must pass. If one complains about wording, change your wording, never the tool.
4. Do not commit. Do not use the network.

Finish with a short note: what you changed, and anything unclear you could not fix without changing a fact.
