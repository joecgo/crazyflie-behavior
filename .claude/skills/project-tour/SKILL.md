---
name: project-tour
description: "Builds or revises the project tour in docs/tour/ (the interactive pages that walk a reader through the project): the user's rules for its reader, style, headings and interactive parts, the evidence each claim needs, the checks, and how the private preview is republished. Use it for any new chapter or section, any edit to a tour page, and the user's feedback on the tour. Argument: the chapter or the feedback."
---

# Project tour

Joe judges the tour by reading it. These are Joe's rules from building and
reviewing chapter 1. When Joe gives feedback that would apply to another page
or chapter too, apply it and add it here in the same task.

## Reader and style

- The reader, in Joe's words: "a curious reader who might skim for 5 minutes,
  or could be drawn in for [a] deep [dive] for their own personal project. Or,
  it could be me, trying to review how things work in a low stress way." Assume
  an engineer's coding skill, not Python or the libraries.
- "It shouldn't read like a review packet." It's a comprehensive tour: lots of
  visuals, diagrams, links and drop-downs, simple at first, deeper by clicking.
- Use the glossary's terms exactly.
- Between words that mean the same thing, choose the glossary's: "a stale
  status", not "a status too old to trust".
- An example starts "For example", not "So": "For example, `land()` then
  lands, even if that status said on the floor", not "So `land()` lands, even
  if that status said on the floor". "So" reads as part of the rule.

## Write for the reader

From Joe's feedback on chapter 1 (2026-11-27).

- A "why" gives the reason, with a case of what goes wrong without it.
  Saying what the code does isn't a why.
- A count names its members: "the four parts: the link, the log blocks,
  the commands, and take-off and landing".
- Describe the project as it is. No history the reader wasn't told, such
  as "before the split"; a drop-down about the history itself is fine.
- A cross-reference says what's there, and links it: "Section 5 animates a
  take-off", not "Section 5 flies it".
- A word from the code (a builder, a callback, a forward) gets a plain
  description at its first use, or a drop-down. A detail with no room to
  explain is left to the code's docstrings.
- An edge case the reader can't picture gets an example: a lost link
  "nothing has raised yet" is one that drops during the wait after the
  buzzer's silence.
- An analogy uses a general idea (an interface, a template, a pointer), not
  one language's newest feature. Say what Python does that a C++ reader
  wouldn't expect, such as variables holding references, never copies.
- "Sleep" for a timed pause. "Wait" alone is ambiguous.
- A cause that isn't known is written as possible causes, each with its
  evidence, and the evidence against.
- A diagram that shows a failure also shows what the design does about it.
  A failure with no answer only alarms.
- A figure about a test says what would go wrong without it: the failures
  it prevents, each with its evidence. More than a sentence goes in a
  drop-down above the figure (section 8's "What it guards against"). Write
  them as what a change could cause, not "bring back": the reader would
  take that as a failure that happened.

## Glossary dots

- Dot a glossary term at its first use in every lede, card and drop-down:
  each is read on its own. Not inside a button or a heading.
- A dotted term's pop-up shows its definition from `docs/glossary.md` at the
  pinned commit, which `tools/tour_numbers.py` writes into the page. Run it
  after dotting a new term. A term the glossary doesn't define there stops
  the script: add it to the glossary first, then move the pin.
- "Part" is the glossary's word for the four objects the adapter builds. A
  file is a module, and a folder of modules is a package.
- `tests/docs/test_tour_dots.py` fails while a term the page dots anywhere
  has no dot at its first use in a lede, card or drop-down. Text in a link,
  button, heading, drop-down title, code or diagram doesn't count.
- A glossary word in its everyday sense ("play a part", a drone that
  drifts sideways) gets `<span class="plain">`, which the check skips.
  Reword instead where that reads as well. Read the code before calling a
  use plain: "the PC's clock" is the glossary's *Clock*.
- A part's name before "part" ("the link part") is a use of *Part*, not of
  *Link* or *Command*. A part's name alone, as in a list of the four, is
  dotted when the glossary has it (*Link*, *Log block*, *Command*).

## Cut clutter

- No detail about testing at exactly a limit, such as a test one tick before
  a time limit.
- A list called rules states rules, not what its tests check, and lists
  every rule.
- No placeholder marks, and no note anywhere of which values are placeholders.
- No focus-area tags.
- No project jargon about how the tour is being built ("pass one", "pass
  two"). An unwritten section says in plain words that it's coming.

## Formulas

- Don't write a formula out in words. Give an approximate result for an example
  input, and put the whole formula in a drop-down.

## Names

- Headings are short and plain: "The Parts", not "Meet the parts". Nothing
  cute.
- A reading time is honest about how much there is to take in.

## Interactive parts

- Information a reader needs for a diagram comes before the diagram: for
  example, the drop-down listing the rules sits above the calculator that
  applies them.
- Every interactive diagram opens with a "How to interact" line above it
  (`<p class="interact">`), so the reader sees it before trying the diagram.
  The caption below keeps only sources and notes.
- No switch that opens every drop-down at once, and no reading-time button:
  the page looks bad fully open, and the buttons weren't clear.
- A number a reader would wonder about, such as a firmware limit, gets a
  drop-down saying where it comes from.
- Replaying an animation starts at time 0. Time spent paused or finished
  doesn't count.

## Cards and excerpts

- Lead a card with its code, the call or the type, then example data, then
  a sentence.
- At a term's first use, say what it is in code: a dataclass, a method call,
  a slot.
- Every excerpt's source link sits above its code and names its file, its
  lines, and the class or function that holds them.
- Excerpts are written by `tools/tour_excerpts.py` at the pinned commit,
  never typed: mark the figure `<figure class="code" data-excerpt="PATH:RANGES">`.
  A planted-bug diff and a formula aren't code at the pin, so they stay typed.
- Count an interactive figure's cards before building it. On an overview,
  follow one path in full, and say how the others differ in a sentence at
  each step.

## Evidence

- Every claim links to its evidence: the code or a test at the pinned commit,
  an ADR or a facts register row. A claim with nothing to link is left out.
- No field result without its committed test log or recording, linked.
- A Markdown file opens rendered, never as code: link a heading's anchor
  (`ARCHITECTURE.md#5-timing-and-threads`), not `?plain=1#L…`.
  `tests/docs/test_tour_links.py` checks both.
- A code excerpt's caption is its file and lines, and what else it links.
  No notes on how the excerpt was edited ("docstring left out"); a cut in
  the code shows as `...`.
- A footer says the architecture and decisions are Joe's and the
  implementation is AI-assisted, with the ADRs as the record.

## Patterns that worked

Joe reviewed chapter 1 and left these with no notes, so reuse them:

- A stack of layers in SVG, each opening a side card (section 1).
- A list of buttons with a side card: modules with a length bar (section 2),
  steps with a time-limit bar (section 7), failures with a numbered chain of
  what happens (section 8).
- A timeline of packets and ticks: click a tick for each value's age in a
  table, and a button that drops packets (section 3).
- An animated flight with a time slider, and a state machine and the
  transcript's sends that follow it, with clickable failure branches
  (section 5).
- A calculator with example presets that highlights the rule that decided
  (section 6).
- A strip of every case a test runs, grouped and coloured by outcome, with
  a numbered button per outcome and a three-line card: where, what the
  design does, how the run ends (section 8, the link lost before each cflib
  call).

What didn't work:

- A step-through of sends whose states used words the page never
  explained, with no consequence shown (section 4, removed).
- A list of planted bugs with every test that failed (section 9, removed
  2026-12-04): Joe found the interaction weak, and the tour doesn't need
  to show how bug planting works.

## Form

- One HTML page per chapter in `docs/tour/`, plus an unnumbered overview,
  `index.html`, before chapter 1, all sharing `tour.css` and `tour.js`.
  No build step or libraries. Three web fonts, Bai Jamjuree for titles and
  labels, Nunito Sans for body text and JetBrains Mono for code (Rider's
  font), with system fonts as the fallback. No more than four fonts in all,
  the code font included. Joe picked Bai Jamjuree for its squared "t" and
  round "o", which match the theme's reference image. Inline SVG, dark theme only
  ([ADR-0096](../../../docs/decisions/0096-the-project-tour-is-one-html-page-per-chapter-pinned-to-one-commit.md),
  [ADR-0098](../../../docs/decisions/0098-the-project-tour-opens-with-an-unnumbered-overview-and-a-tool-writes-its-code-excerpts-from-the-pinned-commit.md)).
- Text runs to one width on every page: the hero's intro paragraph ends
  where the sections' text does, though its font is larger.
- The one outside script is the GoatCounter visit count, the last line before
  `</body>`, the same as the portfolio home page's. Keep it on every page.
  It skips local files, `localhost` and framed pages (facts register).

## Numbers from the code

- Never type a number from the code by hand. Mark it and let
  `tools/tour_numbers.py` write it, read at the pinned commit:
  `<span class="from-code" tabindex="0" data-const="NAME">`, with `data-form`
  for another form (`number`, `hz`, `s`, `cm`, `hours`); `data-formula` for a
  number worked out from constants; `data-const-link` for a link to a
  constant's lines. Inside a `summary` or SVG text, leave out the class (a
  plain `span`, or a `tspan`), so a tap opens the drop-down, not a pop-up.
- A module's length in lines is marked too: `data-module-lines="PATH"` on a
  `span`, and `data-module-bar="PATH"` on a bar's `i`, whose width the script
  writes beside the longest module with a bar on the page. `PATH` is from the
  repository's root.
- `NAME` is a tuning group's field as `--set` names it, `GROUP.FIELD`
  (`reading_limits.stale_after`), found by the group's `NAME`, or a module
  constant's own name (`TICK_RATE`).
- `tour.js` reads a constant with `value("NAME")` or `text("NAME")`, never a
  copy.
- A constant not in the script's `CONSTANTS` list gets a row there, with its
  unit. A new formula goes in `FORMULAS`.
- Stay hand-written: example inputs, the model's own choices, quotes of a
  transcript, and numbers from the facts register (linked).
- Moving the pin: replace the hash on the page, in its full and short forms,
  then run `tools/tour_numbers.py`, `tools/tour_excerpts.py` and
  `tools/tour_link_loss.py` (chapter 1's lost-link cases). List the
  files changed since the old pin (`git diff --name-only`) and check every line link into one of them: the
  link test passes on a link whose lines have only shifted.
  If `FORMAT_VERSION` changed since the old pin, update the Flight Viewer too:
  its `parse()` refuses any other version, and the page then shows an error
  instead of flights.
- A number is shown in its shortest form, with a non-breaking space before
  its unit: "1 s", not "1.0 s". The script does this.
- A number's pop-up shows its name and value as `--set` names it (`reading_limits.stale_after = 0.25`), its docstring with ADR numbers as
  links (a "VERIFY" sentence dropped), and a link to its line. A worked-out
  number shows its formula, a sentence and the sum.

## Colors

- Bars that measure the same thing share one color: every module's
  line-count bar is yellow. Color never carries a meaning the page doesn't
  state.
- A selected button's border takes the color of its owner marker, a side
  bar, a bullet or an outline, on its whole border, never white, and so does its hover highlight. A button with no marker keeps the
  orange accent.
- Diagrams of the same kind look the same on every page. A list of steps or
  layers that opens a side card (the overview's Follow One Reading, chapter
  1's layers) gives each item a side bar in its owner's color and selects it
  in that color. The card's label opens with the owner's dot and name, as in
  "This project · layer", and a legend under the diagram names every color
  it uses. A part no owner color covers, such as the Crazyradio, gets a gray
  bar, also named in the legend. No extra fill to single out one item: say
  it in words ("this chapter").

## Blueprint images

Joe approved these on 2026-11-30, on the overview and chapter 1.

- Every hero has the eyebrow in mono with a "·", the title, the intro, a
  datasheet (`dl.spec`: Drone, Code, then Next or First) and a framed figure
  on a faint blueprint grid. Each page's hero looks different from the
  others at a glance, and its figure shows that page's own idea (Joe,
  2026-12-01). The hero's figure is the one exception to "no background, no
  border, no words".
- The overview's hero matches joecgo.com's: a two-line title, the intro and
  the datasheet on the left, and on the right a drawing with a readout strip
  under it, a tick counter at the tick rate (`TICK_RATE`, still for reduced
  motion) and a key. On a phone the drawing sits between the title and the
  intro. In the drawing, three icons of equal size, evenly spaced on a faint
  blue centerline with a dimension line underneath, in the three owner
  colors (this project's code, cflib, the drone). Telemetry streams from the
  drone to the PC and commands from the PC to the drone, as dots in the color
  of whoever made the data, as in the overview's snapshot. The drone's down
  range sensor reads the floor.
- Chapter 1's hero is an assembly drawing (Joe, 2026-12-02): a one-line
  title over the intro, then a full-width sheet with the drawing and a
  parts list side by side, and the datasheet in one row beneath. The
  drawing shows the four parts over the adapter's housing, which sits on
  cflib, with a legend of the owner colors. The parts drop into their slots
  in turn, stay seated about 6.5 s after the last one lands, and lift out
  again (`setupAssembly()` in `tour.js`). Each part's own picture plays only
  while it's seated, long enough to play through, and freezes while the part
  is out. Still, they sit in their slots. No big chapter number.
- Parts are lettered A to D, in balloons and in the list, never numbered:
  numbers are the sections'. The list gives each part's name, its job in
  section 2's words, and its module; the adapter itself is the last row,
  with no letter. On a phone each module's name goes under its part.
- A part's icon reuses the picture the tour already has for it: the link,
  the plug going into its socket (section 7); the log blocks, cflib's train
  of packets (section 3); the commands, the up and down arrows either side
  of the drone (section 4, Commands); take-off and landing, the drone
  climbing out of the bad-flow zone (section 5). Each picture keeps its
  owner colors.
- Code in a hero breaks only at a `<wbr>` after a dot or an underscore, or at
  a space, never inside a name, so a line never wraps by one character.
- Each section's number lives in its title image, in the top-left corner, in
  orange with a short rule under it, like a drawing's sheet label. A small
  drawing of the section's idea sits below and to its right. No line under
  a section image.
- No background, no border, no words. Thin lines, inline SVG, styled by the
  `.blueprint` classes in `tour.css`. An owner color in a drawing means that
  owner, as everywhere on the page; anything else (a floor, a frame, an
  error mark) is the faint blueprint blue.
- The images are decoration (`aria-hidden`): the heading carries the
  meaning. A moving part, such as packets on a dashed line, stops for a
  reader who prefers reduced motion.
- Recognizable beats clever. Draw a picture an engineer already knows: a
  padlock, a timing diagram, up and down arrows for take-off and landing, a
  check mark. Not an abstract mark the reader has to decode (a wavy line over
  a ruler for two threads), and not a pun (spools of thread).
- One idea per drawing, in a few strokes, readable at its small size. Leave
  out a detail that only shows when the drawing is enlarged.
- Balance it: icons of equal size, spaced evenly and centered on one line,
  with the drawing mirrored where the idea allows it (take-off and landing
  arrows on either side of the drone).
- Every drawing moves, in a loop of a few seconds, and the motion shows the
  section's idea happening: packets and ticks scrolling across a timing
  diagram, a drone stopping at a failure and landing, a plug going in. A
  motion that only decorates (a line drawing itself for no reason) adds
  nothing. Keep the pause between loops long enough to read the still
  picture, and make quick things quick: a check mark draws in under a
  second.
- Motion is smooth: a moving part eases to a stop and eases along a curve,
  sampled along the drawn path so it follows the line, never jumping between
  corners.
- Nothing moves for a reader who prefers reduced motion, and the still
  picture then shows the idea's end state (the drone landed, the break
  showing).
- The same idea gets the same drawing on every page: the overview's A
  Command and chapter 1's Commands share the take-off and landing image.
- A new section gets a new drawing in the same style, shown to Joe before
  it's committed, with two or more options when the idea is hard to draw.

## The how-to box

- The word "dots" in "Words and numbers with dots" is itself dotted, as the
  example, and its pop-up is a joke definition of dots: "See dots", where "dots" opens
  the same pop-up (`data-pop-title`, `data-pop-see-itself`, `data-pop-from`
  on the span). Keep it on every page.
- The box lists only what its page has: no "Start simple" box, since a
  summary first is implied, and "Go deeper" only on a page with drop-downs.

## Check and publish

1. Run `.venv\Scripts\python tools/tour_numbers.py` and
   `.venv\Scripts\python tools/tour_excerpts.py`, then
   `.venv\Scripts\python -m pytest tests/docs`.
2. Open the page at desktop and phone widths, and try what changed: click it
   on the desktop, and tap it in a phone emulation (Playwright's devices), since
   a tap also focuses an item and a phone can draw its own focus ring. Headless
   Edge won't make a window narrower than about 500 px: for a phone, load the
   page in a 390 px iframe.
3. Republish the private preview at the same URL (`docs/next-up.md` or the
   tour's work order has it), from a copy without the document-skeleton lines
   (doctype, `html`, `head`, the two `meta` lines for charset and viewport,
   `body` and their closing tags), with `tour.css` and `tour.js`.

## Publish to the portfolio

The live tour, `https://joecgo.com/crazyflie-project-tour`, is built by
`joecgo/portfolio` from this repository's `docs/tour/` at one pinned commit,
the one in its `crazyflie-project-tour.commit`. Its `build-site.sh` fetches
that commit and writes each tour file byte for byte as committed, and its
GitHub Actions workflow deploys the site on a push to `main`. Nothing is
copied by hand. No test notices a stale pin, so run these steps after any
tour change Joe accepts, once it's on `main`.

1. Clone `joecgo/portfolio` into the scratchpad.
2. Set `crazyflie-project-tour.commit` to the full hash of the `main` commit
   to publish.
3. Run `./build-site.sh`, and check that `_site/crazyflie-project-tour/`'s
   files match `git show <commit>:docs/tour/<file>` (SHA-256).
4. Show Joe the change, and commit and push only after Joe's OK. The push
   to `main` deploys.
5. Once the workflow's deploy passes, download the live files and compare
   each one's SHA-256 with `git show`'s. If they differ, the site may not
   have updated yet: compare again later, and don't report it live until
   they match.
