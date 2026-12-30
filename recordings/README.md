# Recordings

Each run of a program writes one recording here, as JSON Lines
([ADR-0034](../docs/decisions/0034-recorded-flights-as-json-lines.md), amended
2026-12-17: the folder is committed). Read one with `read_recording`, which
reads `.jsonl` and `.jsonl.gz`.

- **Real flights** are named as the program wrote them, by start time and
  program: `2026-12-15_15-50-01_hover.jsonl`. They're committed as the
  program wrote them, uncompressed. When a new format version comes, the older
  ones are converted to it once, and the header's `converted_from` says from
  which.
- **`<name>.landing.json`** beside a real flight is where it was measured to
  touch down on the floor, in centimeters from its take-off mark (forward and
  left positive), with the test log the measurement comes from. A recording
  doesn't hold it.
- **`mock-runs/<name>_mock.jsonl.gz`** is the same program, with the same
  arguments, at the same commit as the real flight `<name>`, run on the mock
  adapter. Two real flights with the same arguments share one mock run, named
  for the first: `2026-12-15_15-57-55_hover_mock.jsonl.gz` is also the mock
  run of `2026-12-15_15-58-23_hover` and `2026-12-15_16-07-56_hover`.
  A real flight that ended before take-off, or was killed while it hovered,
  still gets the full mock run of its arguments.

The project tour's chapter 4, the Flight Viewer (`docs/tour/flight-viewer.html`),
reads these files at the commit its links are pinned to.
