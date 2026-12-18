# 0034: A recording is one JSON Lines file per run; chosen ones are committed compressed

- **Status:** Accepted. Amended by [ADR-0087](0087-a-recordings-first-version-strings-for-non-finite-floats-no-adapter-events-and-a-last-line.md) (2026-11-22): non-finite floats as strings, the first version's events, a last line for how the run ended, old logs converted on demand. Amended by [ADR-0092](0092-cited-analysis-scripts-are-committed-to-analysis-and-the-snapshot-line-goes-after-the-first-recorded-session.md) (2026-11-24): the snapshot line goes once the first recorded session's recordings match it. Amended 2026-12-11: a reader refuses any format version but its own (see "Amendment, 2026-12-11"). Amended 2026-12-17: `recordings/` is committed, no longer git-ignored (see "Amendment, 2026-12-17"). Amended by [ADR-0121](0121-take-off-and-landing-events-reach-the-recording-through-a-drone-interface-method-read-after-the-send.md) (2026-12-17): the committed version 2 recordings, the mock runs included, are converted once, not only when a replay test needs them. Closes backlog #150.
- **Date:** 2026-11-01
- **Origin:** AI recommendation accepted. On 2026-12-11, refusing older versions, and recording it as an amendment here: mine. On 2026-12-17, committing the recordings folder: mine.

## Context

Replaying recorded flights in automated tests (focus area 5) needs the
recorded data somewhere, in a format a test can read back. Today the run log
writes the whole snapshot every tick at debug level: about 1.6 KB per tick,
about 13 MB for a 7-minute flight at 20 Hz (measured 2026-10-30), as text
meant for people, not for replay. `.gitignore` blocks recorded data. Backlog
#11 (closed) asked where it lives, in what format, and whether to use Git LFS.

## Options considered

- **A. Keep the text log** and parse it for replay: nothing new, but parsing
  log lines is fragile, and the log is already large.
- **B. JSON Lines, one file per run:** one JSON object per line, readable
  with the standard library, appendable as the run goes, and a crash loses
  at most the last line.
- **C. A binary format** (for example NumPy or Parquet): smaller, but a new
  dependency and not readable by eye.
- **Storage:** Git LFS for every recording, or a git-ignored folder with
  chosen recordings committed compressed.

## Decision

Option B, with a git-ignored folder.

- **One recording per run**, in `recordings/`: a header line (the git
  commit, the program, the adapter, the settings, the format version), then
  one line per tick: the snapshot, the command requests and their verdicts,
  the events and the tick's timing.
- **Chosen recordings are committed compressed**, for replay tests and as
  field-test evidence. No Git LFS: a few compressed files don't need it, and
  it adds a service and a quota.
- **The text log drops its per-tick snapshot line,** since the recording now
  holds it. The text log stays for people.

## Consequences

- **Pitfall: the format version.** A replay test reads recordings made by
  older code, so every format change must bump the version. A reader refuses
  an old version (amended 2026-12-11).
- Writing the recording joins the logging question: it must never block the
  tick (ADR-0026, [ADR-0035](0035-console-output-on-a-background-thread.md)).
- `.gitignore` changes to ignore `recordings/` but allow the committed,
  compressed ones.
- Glossary: *Recording* added. Backlog #11 is closed.

## Amendment, 2026-12-11

- **A reader refuses any format version but its own,** and names the one it
  found.
- **An old recording is converted only if a replay test needs it,** the same
  pattern as ADR-0087's old logs.

## Amendment, 2026-12-17

Joe's decision, in his words: "make a change to commit the recordings folder
(no longer git ignore)". It replaces "chosen ones are committed compressed"
and the git-ignored folder above.

- **`recordings/` is no longer git-ignored.** Its recordings are committed,
  not only chosen ones. The real flights are field-test evidence worth
  keeping, and the six from 2026-12-15 are about 1.9 MB as written (about
  205 KB with gzip).
- **Compressing is no longer required.** The reader reads `.jsonl` and
  `.jsonl.gz` (ADR-0092), so a recording can be committed as the program
  wrote it.
- **Pitfall:** a mock run from the repository root also writes to
  `recordings/`, so it shows as a new file next to the real flights. Tests
  that run a program change to a temporary folder first, so they don't.
- Still no Git LFS.
