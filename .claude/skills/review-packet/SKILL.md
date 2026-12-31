---
name: review-packet
description: "Writes the review packet for one of the user's code reviews in the crazyflie-behavior repo, to drafts/review-packets/<date>.md, and posts the findings and decisions as comments on the review's pull request: the reading order of the source files with the scale of each change, the files, classes and methods removed, added, moved or renamed, what changed in each and why, new log messages, new and changed test names, the findings with their lines, and explain-back questions. Short and plain, for the user to read beside the pull request. Use it before one of the user's code reviews, after /project-review, whose findings it takes from docs/review-queue.md. It also works on a range no project review covered, and says so. Argument: a commit range (default: from the last reviewed commit in REVIEW.md's review log to main)."
---

# Review packet

The user reads the code at review points, as a pull request in PyCharm. The
packet tells them, before the first file is opened, which files to read in
what order, what changed and why, and what the project review found. Its
explain-back questions show whether they can defend the change.

**It's for the user to read, not Claude.** Keep it short and plain:

- Plain sentences. No REVIEW.md question numbers, work-session names, or bare
  decision letters ("your C2"): say what was chosen.
- Ask the user to read only `.py` files outside `tests/`. Tests are read by
  their names (section 5); docs aren't read at review.
- Findings sit at their lines, as comments on the pull request, so PyCharm
  shows each one where the user is reading.

It's apart from `/project-review` because the two run at different times: a
project review before every commit to the safety layer, the Crazyflie
adapter or the tick loop, and a packet only before one of the user's code
reviews, over everything since the last one.

## Arguments

`/review-packet [range]`: a commit range. Default: from the "Reviewed up to"
commit in the last filled row of `REVIEW.md`'s review log to `main`. Once
the `reviewed` branch exists it marks the same commit. If the two disagree,
stop and ask: one of them is wrong, and the range would be too.

Before a review, `REVIEW.md` ("My reviews") runs it on
`reviewed..review/<date>`, which holds the same commits.

## Keeping it cheap

After a `/project-review`, the packet takes about four steps. Batch the
reads into one shell call. Without a project review, don't run one inside
the packet: say so, as step 1 does, and let the user choose.

## Steps

1. **The findings.** Read `docs/review-queue.md`: "Project reviews" says
   what has been reviewed, "Findings" what was found, and "Explain-backs"
   which questions are waiting. If a report on the
   range is also in this conversation (its `ReportFindings` call), use its
   fuller wording.
   - If the listed reviews cover the range, its findings are section 6. If
     they cover only part, section 6 says which part.
   - If none covers any of it, the packet's first line says so: "No project
     review is listed for this range; run `/project-review` first for a full
     list." Section 6 then lists the queue's findings in the range and the
     fixes the commits' messages describe. Suggest `/project-review` to the
     user in the reply too.
2. **Read, in one batch:** `git log --oneline` and `git diff --stat` over the
   range; the test names added or changed in `tests/`; the added lines that
   log or print; the project imports of each touched `.py` file; and, for each finding and each
   decision with a `file:line`, the line it points at in the range's last commit, with line numbers.
   In the same batch, list the names for section 2:

   ```bash
   .venv/Scripts/python .claude/skills/review-packet/list_names.py <old commit>..<new commit>
   ```
3. **Write the packet** to `drafts/review-packets/<date>.md` (Pacific date).
   Open it with three lines: the range, the pull request (or the branch it
   will come from, since `REVIEW.md` writes the packet first), and which
   project review the findings come from. Then:
   1. **Reading order.** A table of each touched `.py` file outside `tests/`,
      and each touched file of code that supports the tests (a `conftest.py`,
      a shared fake or helper), and the scale of its change in a few words
      ("two comments", "one option removed", "its initial climb
      rewritten"). Every row names its change: when it repeats another
      file's, "the same change as `hover.py`", never a bare "the same". No
      instruction on how to read it. A file comes after the project files it
      imports.
   2. **Removed, new, moved and renamed.** Every file, and every class,
      function and method outside `tests/`, from `list_names.py`'s output,
      grouped by file. Renames come first, old name beside new, then moves
      with both files, then what's removed, then what's new. A name is in
      one group only. The script only guesses at renames and moves: check
      each in the code, and look for ones it missed, where the body was
      rewritten too. List a class that's wholly removed or new by its name
      alone, without its methods. Say so when a name now means something
      else, or is another kind of thing. Leave out an empty group.
   3. **What changed.** Two plain lines per file in the reading order, and why,
      under the same rule against a bare "the same". Then one line for each new
      class or module-level object: whether it stays in its module by
      ARCHITECTURE.md's "When to split a module".
   4. **New log messages**, each beside the condition that prints it.
   5. **New and changed tests**, by name, grouped by file. The user reads
      them as a spec.
   6. **Findings.** A table: the finding in a few plain words, where it is
      (`file:line`), and what happened to it. Each one is also a comment on
      the pull request (step 4).
   7. **Explain-back questions:** one for each significant change, with a few
      words on why it counted. Use only glossary terms, and put no answers in
      the packet or the comments. At most two parts each, in concrete words,
      with the code it needs quoted in it (`CLAUDE.local.md`'s Teaching mode).
      Then every question in the queue's "Explain-backs", even one from
      before the range, with its number and code as written. If one already
      covers a change, don't write a second.
4. **The comments.** Draft one per finding in `docs/review-queue.md` (and any
   from this range's project review not in it yet), and one per decision with a
   `file:line`, each at its line in the pull request's last commit. The queue's
   decisions also go in the review's summary as a list. Each comment starts
   with **"Claude:"**, since they post under the user's GitHub account and the
   user's own comments are the review's record. One or two sentences: a
   finding, then its outcome; a decision, how it was made (the queue says),
   then why. A line comment only attaches to a line inside the pull request's
   diff; a finding or decision with no such line goes in the review's summary
   instead. Post them without asking (the user's standing yes), as one review:

   ```bash
   gh api repos/<owner>/<repo>/pulls/<number>/reviews --input <review.json>
   ```

   with `commit_id` set to the pull request's last commit, `event` set to
   `COMMENT`, the summary in `body`, and each comment as `path`, `line`,
   `side: "RIGHT"`, `body`. Write the JSON to the scratchpad. Then check
   each comment's `path` and `line` in the pull request's comments. If the
   pull request isn't open yet, post them right after it's opened. Once the
   comments check out, empty all four lists in `docs/review-queue.md`,
   keeping the "The next one is" line. The explain-backs' notes stay in
   `drafts/explain-back-notes.md` until each is answered.
5. **Hand it over.** Give the user the packet's path and the pull request's
   link. The pull request's description names the packet. Committing,
   pushing and opening the pull request follow `REVIEW.md` ("My reviews"),
   each on the user's yes.

## Rules this keeps

- No commit, push or pull request without the user's yes. Comments on the
  review's pull request need none. The packet lives in `drafts/`, which git
  ignores.
- It fixes nothing. Findings are the user's call, as in `/project-review`.
