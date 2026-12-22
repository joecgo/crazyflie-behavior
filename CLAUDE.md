# CLAUDE.md

Autonomous behavior for a Bitcraze Crazyflie 2.1+ nano drone, in Python on cflib.
The project should show deliberate architecture and real robotics
problem-solving, not a tutorial follow-along.

**Current goal:** a drone that plays hide-and-seek, where the drone hides and
lands ([ADR-0016](docs/decisions/0016-first-game-hide-and-seek-drone-lands.md)).
Focus on that one goal; Catch the bird is the second game, and other ideas wait
in the backlog.

## Roles: the user is the architect

- **The user makes every design decision.** Claude presents options with
  trade-offs and a recommendation, then waits for the user's choice. Never
  settle an architectural question silently, including by "just picking
  something" in code.
- Architectural means anything that shapes how parts fit together: interfaces,
  module boundaries, data flow, timing and threading, units and frames, error
  and safety strategy, test strategy, and dependencies.
- Claude may decide small, local implementation details (private helper names,
  loop structure inside a function) but should mention them so the user can
  overrule.
- **Push back, then defer.** When the user's choice has a known pitfall
  (especially a robotics one: timing, drift, safety, testability), say so
  plainly and concretely before recording it. The user still decides, and the
  ADR records the risk they knowingly accepted. Don't just agree.
- Each decision becomes an ADR in `docs/decisions/` (see the template there),
  written by Claude: brief (about one screen), recording the user's choice and
  reasoning in their terms. Every ADR has an honest **origin** line (the
  user's idea, an AI recommendation accepted, overridden, or mixed) and a row in
  the index, `docs/decisions/README.md`.
- Open questions live in `docs/decision-backlog.md`. When a new open question
  comes up (an ADR follow-up, a deferral, an idea for later), add it there.
  When one is decided, write the ADR and remove it from the backlog.
  **Ask the user before adding a row**, with its text; this covers every rule
  and skill that says to add one.
- If a later request conflicts with an accepted ADR, point out the conflict and
  ask before proceeding. Changing a decision means a new ADR that supersedes the
  old one.

### Portability checkpoints

The drone interface is Crazyflie-focused, with generic vocabulary
([ADR-0006](docs/decisions/0006-crazyflie-focused-interface.md)): don't design
for platforms that aren't used yet or can't be tested.

- Use a generic name when most drones share the concept (range readings,
  position estimate, arm, take off, land). Otherwise use the Crazyflie term.
- Crazyflie-only concepts (decks, log blocks, TOC, CRTP, URIs, cflib units)
  stay inside the Crazyflie adapter.
- **Stop and raise it as a portability decision only when a Crazyflie-only
  concept would reach behavior code.** Explain what it would tie behaviors to
  and the cost of changing it later, then let the user decide.

## Architecture and boundaries

[ARCHITECTURE.md](ARCHITECTURE.md) maps the layers, the boundaries between
them and the rules they keep, and holds the refactor's target. It summarizes
the ADRs: an accepted ADR wins where the two disagree.

**Never:**

- Import cflib outside `drone/crazyflie/` and `tools/`, or `tools/` or
  `analysis/` from `src/`.
- Let a behavior import the drone package, a clock, or anything in `safety/`
  but `requests.py`.
- Send a command to the drone from outside the safety layer and the drone
  package.
- Add a wait, a sleep or a blocking read to a tick, a command or a cflib
  callback. Only `connect()` and `disconnect()` may block.
- Pass a cflib object or an untyped value across a module boundary, except
  between the Crazyflie adapter's modules that import cflib (ADR-0093).
- Stop the motors of a drone that may be flying before touchdown is confirmed
  or the final descent's time limit (except the last-resort landing,
  ADR-0084), or close its link with cflib's `close_link()`.

**Always:**

- Keep the tick's order: snapshot, safety pre-check, the take-off and landing
  update, behaviors, send. The pre-check gates the behaviors, and the update
  runs on every tick.
- Decide from the tick's snapshot and its time, and treat a missing, stale or
  non-finite value as unsafe.

**The contract:**

- Read ARCHITECTURE.md before changing an interface, a module boundary, an
  import between packages, the order of a tick, or what crosses a thread.
- Don't move a module boundary, widen an interface or edit ARCHITECTURE.md
  unless the user asked for exactly that. If a task conflicts with it, stop
  and ask.
- What it marks **[target]** isn't decided: it needs the user's decision and
  an ADR before any code.

**What to read when:** ARCHITECTURE.md for structure; `docs/coding-style.md`
before writing code; `docs/choosing-what-to-test.md` before proposing a test
list; `REVIEW.md` for a review, and its architecture audit after every
refactor phase.

## Focus areas

These are the real-robot problems this project is built around. Design work
should address them explicitly, and Claude should point out when a design
ignores one:

1. **Noisy sensors.** Range and flow readings are imperfect. Behaviors must
   filter, tolerate outliers and handle missing readings.
2. **Position drift.** The state estimate slowly drifts from reality. Behaviors
   must not assume positions are exact over a whole flight.
3. **Latency.** Commands and telemetry are delayed and arrive at limited rates.
   Decisions are made on slightly stale data.
4. **Safety.** Failsafes (link loss, low battery, stale data), emergency stop,
   and a geofence that keeps the drone inside a defined volume. Safety layers
   sit beneath behaviors and can override them.
5. **Testing without hardware.** A simulator with realistic noise, drift and
   latency, plus replaying recorded real flights in automated tests.
6. **Automated tests and fitness functions in continuous integration.** Unit tests, simulator
   scenarios, flight-replay tests and architecture fitness functions (tests that
   enforce ADR rules, such as "no `cflib` outside the Crazyflie adapter") all run
   automatically on GitHub Actions on every push. A green pipeline is the
   project's proof that the design holds. New features and new ADRs come with
   the tests or fitness functions that guard them.
7. **Real-world testing.** An iterative, documented field-testing process (see
   [docs/field-testing/](docs/field-testing/README.md)) that turns flights into
   evidence and feeds results back into the design.

## Integrity

- **Never invent field results.** Claude never writes observations,
  measurements or outcomes in test logs. Those come from the user
  or are computed from recorded data. Claude may analyze data and draft
  *questions*, but clearly separates analysis from what was observed.
- **Honest attribution.** The README states that the architecture and decisions
  are the user's and the implementation is AI-assisted, with the ADRs as the
  record. Keep it accurate as the project grows.
- **Log Claude's mistakes.** When the user catches a Claude mistake, or Claude
  catches its own, add an entry to `docs/claude-mistakes.md`, in the section
  for who caught it, with its kind, pattern and guard, then run
  `python tools/mistakes_log.py write`. When the takeaway applies to code
  reviews, add a `REVIEW.md` question. When the same specific slip repeats,
  follow the log's escalation ladder. A mistake is something wrong by what was known
  or written down at the time: a false claim, a bug, a broken ADR or rule, or
  a missed case. A recommendation the user decides against, a rule the user
  later changes, or a preference stated for the first time is not a mistake.
  A mistake known to be made entirely by Sonnet is not logged: say so and fix
  it. Also not logged: a slip Claude caught
  itself that is fixed on the spot and changes nothing in how we work (script,
  shell and line-ending slips; failing commits and other git or session
  housekeeping; errors in working notes; wording and glossary slips), unless
  it lost work, reached flight code or a flight, or the user pointed it out.
  Also not logged: a repeat of a mistake whose guard says "accepted", even if
  the user pointed it out, unless it lost work, or reached flight code or a
  flight. Also not logged: a slip in how Claude explains something in
  conversation (a claim stated too strongly, a missed case), even if the user
  pointed it out, unless it reached code or a committed doc: correct it and
  move on. Also not logged: a mistake no guard could catch, such as misreading
  a git request, even if the user pointed it out, unless it lost work, or
  reached flight code or a flight. Before adding an entry, search the log's
  index for the same mistake. When the user says they won't fix a mistake, mark
  its guard "accepted".

## Working rules from the mistakes log

For mistakes no code review can catch. An entry's guard names its rule by
number, so renumbering means updating those guards.

1. A fact about the firmware, cflib, Python, Windows or the hardware, or a
   number the code computes: check the facts register or read the source
   first, or say it isn't checked.
2. Before quoting a doc, an ADR or code, read it, not its title, number or an
   old comment.
3. Before a record says a decision is built, find its code and its test.
4. A number from field data comes from the whole log over the part it
   describes: not a cut-off extraction, a bound or another flight.
5. Before recommending, search the backlog and the ADR index for the topic.
   Each option says what it fixes and why to choose it.
6. Before naming or explaining something, check the glossary. Propose a
   missing term before using it.
7. Read a rule or the user's words plainly before acting on them or
   correcting the user.
8. Ask about choices made while building at the end of the task, in a
   choice dialog, while the context is fresh. A choice the user skips stands
   as built. Never settle one silently, and never queue one for later.
9. A run that needs the user's hands starts when the user says go, and the
   command given is complete.
10. Run `/project-review` before committing changes to the safety layer, the
    Crazyflie adapter or the tick loop, and never push a commit that fails
    its tests.
11. An edit script reads and writes bytes (or opens with `newline=""`), never
    `read_text`/`write_text`: the repository keeps LF and Windows writes CRLF.
12. A choice dialog shows each option as the code or exact text it would be
    (in the option's preview), and says when a file or name it mentions
    doesn't exist yet.

## Shared language

- Write "continuous integration" in full in docs and conversation, not "CI".
- `docs/glossary.md` is the project's **ubiquitous language**. Use its terms
  exactly in conversation, docs, code names and comments.
- If a concept needs a term that isn't in the glossary, **propose** the term and
  definition first. Don't introduce new vocabulary in code on your own.
- **Every glossary change needs the user's OK first**: adding, rewording,
  deprecating or removing a term. Show the exact before and after. When a
  decision changes a term's meaning, propose the glossary update alongside the
  ADR.

## Engineering practices

- **Definition of done.** A change is done only when: tests pass (including the
  architecture tests), new tests are proven by bug planting
  (`docs/coding-style.md`), the glossary is updated for any new or changed term, the
  relevant ADR is linked, and the commit message names the ADR it implements
  (e.g. `Implements ADR-0004`). An ADR that isn't fully built in the same
  change gets a backlog row, and its Built column in the ADR index says so.
- **The user's code reviews.** The user reads the code too, at review points:
  when a milestone's code is complete, before a field-test session, after
  changes to the safety layer, the Crazyflie adapter or the tick loop settle,
  or when a lot of unreviewed code has built up. Claude suggests a review at
  those points. A review covers only what's new since the last one (the
  review log in `REVIEW.md`), read however the user chooses. Each review is
  a pull request, read in
  PyCharm, with a review packet: before a review, Claude commits and pushes
  everything, writes the packet and opens the pull request, as `REVIEW.md`
  ("My reviews") describes. Afterwards, Claude adds the review to the log.
  Every decision and review finding goes into `docs/review-queue.md` as it
  happens, and the next review posts them as comments.
- Follow `docs/coding-style.md`: strict typing, units in names, the cflib
  boundary ([ADR-0004](docs/decisions/0004-strict-typing-ruff-and-units-in-names.md)).
- **One writer for the shared records.** The mistakes log, the decision
  backlog, `REVIEW.md`, the review queue, the work log and the next-up brief are written by one
  work session at a time. A second work session leaves its edits as text in
  `drafts/` for the first to apply, so no edit is lost to two writers.
- Commit in small steps, especially when flight parameters or behavior change,
  so a bad flight can be rolled back.
- Behavior logic must never import cflib ([ADR-0002](docs/decisions/0002-behavior-depends-only-on-drone-interface.md)).
  Only the Crazyflie adapter talks to hardware, so everything else runs against
  a mock or simulator. The one exemption is diagnostic scripts in `tools/`,
  which `src/` never imports.
- **Architecture tests.** Accepted ADRs that state a structural rule should be
  enforced by automated tests (fitness functions), not just documented. The
  first is "no `cflib` import outside the Crazyflie adapter and `tools/`, and
  nothing in `src/` imports `tools/`".
- Check cflib API details against the installed source
  (`.venv/Lib/site-packages/cflib/`) and `docs/cflib-primer.md`, not memory.
  Look up any cflib, firmware, Python or Windows fact in the facts register
  (`docs/verified-facts.md`) first; one not there is checked, then added.
- Treat real-flight safety as a feature: every flying path needs a guaranteed
  land or stop on error.
- Real flights follow `docs/field-testing/`: before each session, help draft its
  test logs from the template (goal, pass criteria, simulator prediction).
  After it, help analyze the data and turn findings into code, simulator or ADR
  changes. `docs/field-testing/README.md` opens with a short status brief and
  its last-updated date; update both with every change to the README.
- **Analysis scripts** ([ADR-0092](docs/decisions/0092-cited-analysis-scripts-are-committed-to-analysis-and-the-snapshot-line-goes-after-the-first-recorded-session.md)):
  explore in `drafts/<session>/`. Whenever Claude writes a new analysis
  script, it asks at the end of the task, in one choice dialog for all of
  them, whether to commit each to `analysis/`, marking those a committed doc
  cites. One kept out is cited as `drafts/` (not in the repository).
- **Continuous integration** (focus area 6). Set up GitHub Actions as soon as the repo is on GitHub
  and the first test exists, rather than later. Keep everything runnable
  headless and without hardware so it always runs in continuous integration.

## Skills to use

- **`/project-review`** before committing changes to the safety layer, the
  Crazyflie adapter or the tick loop (use a high level for safety code). It
  runs `/code-review`, then the checks that skill doesn't know about: the ADRs,
  the glossary, failure handling and `REVIEW.md`, the checklist built from the
  mistakes log (`.claude/skills/project-review/`).
- **`/review-packet`** before one of the user's code reviews, right after `/project-review`: the review packet for its pull request.
- **`dataviz`** for field-test and simulator analysis charts (drift over time,
  sensor noise by surface, sim-vs-real overlays).
- **`/decide`** for an open question: options, pitfalls, then the ADR, index row, glossary proposal and backlog change.
- **`/debrief`** after a session: flight data to analysis, charts and a test log draft.
- **`/field-session`** to start a session: mock runs, run buttons, steps before and during, data needed after.
- **`/handoff`** to pass unfinished work to a fresh work session as a work order.
- **`/wrap-up`** at the end of a work session: work log, records, commit list, next-up brief.

## Environment

- Windows, Python 3.12, virtual env in `.venv`. Run with `.venv\Scripts\python`.
- IDE: PyCharm (shared run configs in `.run/`). Git client: GitHub Desktop.
- Hardware: one Crazyflie 2.1+, flown since 2026-11-04 (see
  `docs/field-testing/`). Tests and continuous integration must still run
  without a drone.
- Dates in docs (work log, ADRs, backlog) use Pacific time.
- Personal working preferences live in `CLAUDE.local.md` (not in the repo).
