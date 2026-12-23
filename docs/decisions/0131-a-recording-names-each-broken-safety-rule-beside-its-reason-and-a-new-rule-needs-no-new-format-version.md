# 0131: A recording names each broken safety rule beside its reason, and a new rule needs no new format version

- **Status:** Accepted, not built. Amended 2026-12-23: the sentence is a *message*, recorded under `message`, by the coding style's reason-or-message rule. Amends [ADR-0041](0041-failsafe-tests-inject-a-fault-into-the-pre-check.md) (how the failsafe program judges its pass), [ADR-0087](0087-a-recordings-first-version-strings-for-non-finite-floats-no-adapter-events-and-a-last-line.md) (what a recording keeps of a failed safety pre-check), [ADR-0089](0089-a-golden-file-of-the-current-format-version-makes-a-format-change-fail-the-tests-until-the-version-goes-up.md) (the golden file doesn't hold every safety rule) and [ADR-0124](0124-the-safety-layers-rules-become-rule-lists-and-one-shared-check-finds-a-missing-stale-or-non-finite-value.md) (a rule gives its name with the reason).
- **Date:** 2026-12-22
- **Origin:** AI recommendation accepted, for every part (backlog #214, closed, through `/decide`). That a refusal should say more than a sentence was mine (ADR-0128).

## Context

A recording keeps each safety pre-check failure and each refusal as a
sentence, such as "battery at 3.00 V (land below 3.20 V)". To know which rule
broke, code has to match the wording, and none does. So the failsafe program
passes whichever rule broke on the tick that forges the low battery. In a trial
on the mock adapter (2026-12-22, `drafts/214/same_tick_fault.py`, not in the
repository), it passed with a crash reported on that tick. It also passed with
a stale battery reading, when the low-battery rule never broke. In all six of
its recorded runs, two of them flights, the low battery was the only failure.
ADR-0128 already gives a refusal its rule in code.

## Options considered

- **A. The name and the sentence (chosen).** Code compares names, and people
  read sentences. The recording format changes.
- **B. Only the name.** The smallest. The numbers are still in the tick's
  snapshot and the header's tuning values, but a reader has to look them up,
  and the logs, which have the sentences, aren't committed.
- **C. Names in code, not in the recording.** No format change now, and the
  failsafe program can still check. But a replay test would have to compare
  sentences, and adding the names later is a format change of its own.

## Decision

**A.** The name is for code and the sentence is for people, so a sentence can
be reworded without breaking anything that reads recordings.

- **In the recording,** each pre-check failure is
  `{"rule": "low_battery", "message": "battery at 3.00 V (land below 3.20 V)"}`,
  and a refused verdict gains the same `rule`. A refusal still gives only the
  first broken rule.
- **A name says what's wrong,** such as `not_armed`, not what's required: a
  refusal marked `armed` reads backwards.
- **One enum holds the names,** in `safety/requests.py`, the only safety module
  a behavior may import, so ADR-0128's refusals use it too. It also names the
  refusals from outside the rule lists, such as "the flight is over". Working
  name: `SafetyRule`.
- **A rule's function returns its name with the message,** so the two always
  agree. Six of them hand a missing value to the rule that requires it. In a
  run, the pre-check or an earlier rule catches that first. But with the names
  kept in the lists, a replay that runs `judge` by itself would get `not_armed`
  when there's no drone status at all.
- **The failsafe program passes only if the low battery is the only broken
  rule.** For that, the safety layer keeps the failed tick's broken rules.
  Today it keeps only that the pre-check failed.
- **A new rule needs no new format version.** The golden file holds an example,
  not every rule, and the reader keeps a name as plain text, so it reads one it
  doesn't know. Under ADR-0089's rule, each new one would leave the older
  recordings to be converted.
- **A recorded name never changes.** A test lists every rule's name, so
  renaming one, or a rule without one, fails it.
- **Built with the rest of backlog #30,** which changes the verdict and the
  recording format anyway.

## Failure modes

- **Inputs:** nothing changes. A missing, stale or non-finite value breaks the
  same rules, and every verdict and pre-check result stays the same.
- **Backups:** none change.
- **Never:** a recording error that stops a flight (ADR-0088). A rule without a
  recorded name would stop the recording on the tick the failsafe fires; the
  test above prevents that.
- **Always eventually:** a failed safety pre-check still ends with the drone
  landed and its motors off (ADR-0030).

## Consequences

- Easier: a replay test or an analysis script finds a failure by its name.
- Harder: flown safety code changes, so the build needs a project review, and
  Failsafe low and Failsafe high flown again.
- **Pitfalls accepted:** a name can't be improved later. And since the reader
  takes any text, a misspelled name in an analysis script finds nothing and
  gives no error.
- A failsafe flight where another rule breaks on the same tick now fails its
  test. The drone lands the same way, but the flight has to be repeated.
- The trial's two cases become tests: each must end with exit code 1.
- If the version 3 recordings are converted to the new version, their ten
  sentences need names. They're of four kinds: a low battery, a crash, a tumble,
  and an estimate moving on the floor (counted 2026-12-22,
  `drafts/214/count_rule_sentences.py`, not in the repository).
- Follow-up: build it (backlog #30).
- Glossary: *Safety rule* added, and *Verdict* and *Recording event* reworded,
  on my OK.
