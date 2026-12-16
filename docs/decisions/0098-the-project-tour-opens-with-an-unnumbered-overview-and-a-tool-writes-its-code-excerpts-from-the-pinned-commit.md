# 0098: The project tour opens with an unnumbered overview, and a tool writes its code excerpts from the pinned commit

- **Status:** Accepted. Amended 2026-12-04: a second tool, `tools/tour_link_loss.py`, writes chapter 1's lost-link cases from its pinned commit (Joe took the AI's recommendation; see "Lost-link cases" below).
- **Date:** 2026-11-29
- **Origin:** Mixed: the reader's questions (my brother's), owners in every
  diagram, no attribution in the content, file and lines on the cards
  instead of a file tree, the snapshot's colors and typed values, one
  request in section 3, the class or function in each source link, the
  overview as `index.html`, and converting chapter 1 now were mine; three
  diagrams on an unnumbered first page, their order, a separate excerpt tool
  (after I turned down extending `tour_numbers.py`), the step comments in
  the hand-over, and the small choices while building were AI
  recommendations accepted
- **Extends and amends:** [0096](0096-the-project-tour-is-one-html-page-per-chapter-pinned-to-one-commit.md)

## Context

My brother, a software engineer, read chapter 1 and wanted to start from the
code: the data in and out and how it flows, the real calls, what a command
is (a script, a queue of structs or direct calls), what the telemetry buffer
and the snapshot hold, and where this project ends and cflib and the
firmware begin. Engineers want to see that AI-assisted code is readable and
how it's physically structured. Chapter 1's excerpts were typed by hand. I
asked for no mock-up: each section was built in full, then checked with me.

## Options considered

- **Where:** three diagrams on a new unnumbered first page; two, merging the
  snapshot and the command; the overview as chapter 1, with the adapter and
  the live site renumbered; or the diagrams at the top of chapter 1.
- **Excerpts:** `tour_numbers.py` extended (its name says numbers); a new
  `tools/tour_excerpts.py`; `tour_numbers.py` renamed to write both,
  superseding 0096's line that it keeps its name; or typed excerpts that a
  test compares with the commit.
- **Where the code lives:** a file tree beside the first diagram; file and
  lines on each card; or a fourth diagram of the packages.

## Decision

- **The page:** "Data In, Commands Out", `docs/tour/index.html`, before
  chapter 1, which keeps its number. Three interactive diagrams: *Who Owns
  What* (the round trip in owner bands and thread lanes, then one reading in
  six steps), *The Snapshot* (every field as a tree) and *A Command* (one
  `Arm()` from the behavior to the drone in five steps). Its how-to box
  lists only what the page has. Chapter 1's hero links back to it.
- **Owners:** every diagram colors this project, cflib and the firmware, with
  a legend. A value measured or estimated on the drone is the firmware's,
  even when this project converts, decodes or keeps it; cflib makes none of
  the snapshot's values. No attribution between me and Claude in the
  content; the footer is chapter 1's.
- **Cards:** each leads with its code, then example data, then a sentence.
  Above each excerpt, its source link names its file and lines, and the
  class or function that holds it (a property without brackets). No file
  tree and no fourth diagram. Example values are typed, from one tick, not
  a mock run's (whose drone time is the PC's clock).
- **An overview follows one path:** section 3 follows one request, and how
  the others differ is a sentence at each step. Its last step is "The
  result", since the glossary's *Outcome* is a behavior's.
- **Excerpts:** `tools/tour_excerpts.py` writes every excerpt on both pages
  from their pinned commits, and `tests/docs/test_tour_excerpts.py` fails
  while a page differs. It reads the whole file, so an excerpt that starts
  inside a string or a block is marked right, and shows a cut as `...`.
  Section 9's planted-bug diffs and its formula stay typed, since they
  aren't code at the pin. `tour_numbers.py` keeps its name and its job.
- **Lost-link cases** (amended 2026-12-04): `tools/tour_link_loss.py`
  runs the connect test's lost-link cases against its fake cflib, in a copy
  of the pinned commit's `src/` and `tests/`, and writes each case's call,
  `connect()`'s line and what ends the run into chapter 1. The cases come
  from running the code, which `git show` can't give, and
  `tests/docs/test_tour_link_loss.py` fails while the page differs.
- **Pins:** each page has its own. The overview's is the commit that adds
  the facts register rows it cites. Chapter 1's moves from `0251d46` to the
  commit that adds three step comments to the hand-over in `commands.py`,
  so its excerpt shows the three steps its text names; its transcript text
  follows the two transcript tests left since then.
- **Amends 0096's copy step:** the copy writes four files, each under its
  own name, so the shared address opens the overview and chapter 1 moves to
  `adapter.html`.

## Consequences

- The two pages can show the same code at different commits, so its line
  numbers can differ between them.
- An old link to a chapter 1 section lands on the overview, and visits to
  the shared address count the overview from then on.
- The six-request version of section 3 waits in `drafts/` (not in the
  repository) for a later chapter.
- Follow-ups: backlog #170 (closed) (chapter 2's place and the generator), #176 (closed)
  (`ARCHITECTURE.md` section 5 names only the telemetry buffer as shared
  between threads).
