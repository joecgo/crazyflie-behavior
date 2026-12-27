---
name: project-review
description: "Code review for the crazyflie-behavior repo: runs /code-review for bugs, then this project's own checks (ARCHITECTURE.md, the glossary, the failure-handling rules and REVIEW.md's 12 questions) and reports one ranked list. Use it instead of a plain /code-review whenever you review changes in this repo, and always before committing changes to the safety layer, the Crazyflie adapter or the tick loop. Arguments: a level (default high), fresh for a fresh-context clarity read, a step budget (default 20), and an optional target (a commit, range or path)."
---

# Project review

`/code-review` is good at bugs, but it doesn't know this project: it never
reads `ARCHITECTURE.md` or the glossary, and it skips `REVIEW.md`. This skill
runs it, then the project's own checks, and reports them together.

## Arguments

`/project-review [level] [fresh] [budget N] [target]`, in any
order:

- **level:** low, medium, high, xhigh or max, passed to `/code-review`.
  Default high, which CLAUDE.md asks for on safety code.
- **fresh:** also run the fresh-context read (step 7). On when the changes
  can affect how the drone flies, lands or stops, or what the safety layer
  decides; otherwise off unless asked, because it starts a separate agent and costs more.
- **target:** a commit, a range or a path, passed to `/code-review`. Default:
  the uncommitted changes, since reviews here run before committing.
- **budget N:** the most steps the review takes, where a step is one round
  of tool calls. Default 20. Check `get_usage` halfway through. At the
  budget, stop and report what you have.

## Keeping it cheap

Every step re-reads the whole conversation, so each one costs more than the
last.

- **Batch reads.** One shell call that prints every diff and function the
  review needs, not one call per file. Read the functions around each hunk,
  not whole unrelated files.
- **Verify only safety and correctness.** Spend steps confirming a finding
  (reading a path to its end, planting a bug, checking a library's source)
  only when it could affect safety or correctness. Report the rest as found:
  verified if the diff itself shows it, plausible otherwise.
- **Ask before subagents.** `/code-review` can start subagents that the step
  budget doesn't count: seven of them used up the 5-hour limit on the first
  review of the unpushed ADR-0048 work. At xhigh it has run inline since
  (2026-11-13 and 11-14). At max, or when its instructions ask for subagents,
  tell the user and wait for a yes.

## Steps

Work through them in order, keeping one list of findings. Each finding needs a
file, a line, the claim, and what it costs if it stays.

1. **Scope.** Get the diff the way `/code-review` does, and list the touched
   files. Read new files whole, and changed files by their diff and the
   functions around it.
2. **Bugs.** Run `/code-review` at the level, on the target. Keep its findings
   for step 8 and don't call `ReportFindings` for them: step 8 reports
   everything once.
3. **The design.** Check the changes against `ARCHITECTURE.md`: its pillars,
   the boundaries and imports of the touched modules, and every never/always
   rule. If the change builds a decided plan, check it against the plan too,
   its failure modes included. The build deletes the plan's row and notes file,
   so look for them in the diff's removed lines. Also flag any rule the change
   adds that the user didn't decide, such as when to stop, retry or carry on: a
   rule chosen silently is a finding even if it's good.
   Then the records: for each record the change touches that says something
   is built, running or already done (a backlog row, the glossary,
   `ARCHITECTURE.md`), find the code and the test. A claim with neither is a
   finding.
4. **Names and comments.** Every term in new or changed names, docstrings and
   comments should be in `docs/glossary.md`, and no definition there should
   contradict what the code now does. A comment that copies a fact owned by
   another module or the glossary should point to it instead
   (`docs/coding-style.md`). Read each new docstring as someone who knows only
   the code and the glossary: would it make sense to them? Use common sense
   (`docs/coding-style.md`): an everyday word in its ordinary sense isn't a
   term, a word its one docstring explains needs no glossary row, and a gap
   between a name and its code that its docstring explains isn't a finding.
   Each new class, module or other object the docs or comments name needs a
   glossary row of its own, and each new class or module-level object is
   checked against ARCHITECTURE.md's "When to split a module".
5. **Failure handling.** For each failure or refusal the changed code handles,
   say whether it stops, retries or carries on. Most code follows pillar 6:
   keep going when it's safe, fail safe when it isn't, and always log. A
   behavior written for a field test chooses its own rule and says which in its
   docstring (ADR-0033). Check each new division too: can its divisor be 0, and
   is that refused where the value enters?
6. **The checklist.** Ask all 12 questions in `REVIEW.md`, and name each
   question a finding matched by its number. For question 1, check each claim
   about cflib, the firmware, Python or Windows against the facts register
   (`docs/verified-facts.md`). A claim not in it is checked in source and
   added, or reported as unchecked.
7. **Fresh-context read, only with `fresh`.** Start one general-purpose agent
   with this brief and nothing else from the conversation: the paths of the
   touched files, and "You haven't seen any discussion of this code. Read
   these files and `docs/glossary.md`. Report every docstring or comment you
   can't understand from the code and the glossary alone, every word used in
   a project sense that the glossary doesn't define (not everyday words in
   their ordinary sense, nor a word its docstring explains), and every name
   that says more or less than its code does when its docstring doesn't
   explain the gap. Don't look for bugs." Add what it reports to the findings. The point
   is a reader without the author's context, which is what the user brings.
8. **Report.** A finding that cites a rule (the coding style,
   `ARCHITECTURE.md`, a checklist question) is read against the rule's plain
   words before it's marked verified, `/code-review`'s included. Merge
   everything into one list, most severe first: safety and correctness, then
   conflicts with the design, then names, comments and the rest. Drop
   duplicates, and mark each one verified or plausible. Call `ReportFindings`
   once with the full list, including the `/code-review` findings, using
   categories such as `correctness`, `architecture`, `glossary`,
   `failure-handling`, `review-checklist` and `clarity`. Don't fix anything
   unless asked: design findings are the user's call.

## Afterwards

- Add a line for this review to `docs/review-queue.md` ("Project
  reviews"), even when it found nothing, and every finding to "Findings",
  one writer at a time (`CLAUDE.md`, "One writer"). After fixes, update each
  outcome there. A review stopped at its budget says in its line what it
  didn't cover.
- Before one of the user's code reviews, run `/review-packet` next.
- If a confirmed finding is a bug that reached flight code, tell the user at
  once. A guard is added only when they ask for one (`CLAUDE.md`,
  "Integrity").
- After fixes, call `ReportFindings` again with each finding's outcome.
