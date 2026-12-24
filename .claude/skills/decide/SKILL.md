---
name: decide
description: "Turns an open question in the crazyflie-behavior repo into the user's decision and its build plan: searches the backlog, its notes files, ARCHITECTURE.md and the glossary for the topic; gives lettered options, each with what it fixes, why to choose it and whether it breaks a pillar, a recommendation and the pitfalls stated plainly; waits for the user's answer; then writes the plan in the backlog item's notes file, with the glossary proposal and the backlog change, and asks one explain-back question. Use it whenever an architectural question needs deciding (an interface, a module boundary, data flow, timing and threading, units and frames, error and safety strategy, test strategy, a dependency), when a backlog row comes up for deciding, and when a request conflicts with ARCHITECTURE.md or a decided plan. It writes no code. Argument: the question in a few words, or a backlog row number such as #58."
---

# Decide

The user is the architect: every design decision is theirs. Options without
their pitfalls let the user agree to a risk they didn't see, and a choice
settled while writing is one they never made. So the order is fixed: search,
options, wait for the answer, then write it down.

## Arguments

`/decide <question | #row>`: the open question in a few words, or a backlog
row number. With neither, ask which question.

## Steps

1. **Search** (working rules 1, 2 and 5), in one shell call: grep the
   backlog, its notes files in `docs/decision-backlog/`, `ARCHITECTURE.md`,
   the glossary and the commit messages (`git log -i --grep`) for the topic's
   words and a few synonyms. Then read in full only what the hits point to,
   and the code the options depend on.
   - If the design or a decided plan already answers the question, say so
     and stop.
   - If the question would change either, say what it changes.
2. **The options.** Letter them A, B, C. For each: how it works, what it
   fixes, why to choose it, and what it costs. Then the recommendation and
   why.
   - **Pillars:** check each option against `ARCHITECTURE.md`'s pillars, and
     say if one breaks a pillar.
   - Name the focus areas the question touches (`CLAUDE.md`, "Focus areas")
     and say where an option ignores one.
   - A term the options need and the glossary lacks is proposed with its
     exact row.
3. **The pitfalls**, stated plainly: push back, then defer.
   - **For a safety decision** (flight, landing, failsafes, the safety
     layer), the failure modes: for each input, what happens if it's missing,
     stale or wrong; whether any backup fails together with what it backs up
     (a shared sensor, estimate or thread); what must never happen; and what
     must always eventually happen. If a safety gap is put off, does a planned
     feature open it first?
   - **Portability:** if an option would let a Crazyflie-only concept reach
     behavior code, raise it as a portability decision (`CLAUDE.md`,
     "Portability checkpoints").
4. **Wait for the user.** The user often answers from a phone, so each
   question is answerable with a letter or a word, the recommended option
   first and marked. A choice made while writing the options (a threshold,
   a name, a scope) is its own question, or listed for the user to confirm
   (working rule 8). If the user picks an option with a known pitfall, say
   so once, concretely; then write down their choice and the risk they
   accepted. Write nothing until the answer.
5. **The plan**, in the backlog row's notes file,
   `docs/decision-backlog/<NNN>.md`. A decision built right away needs no
   file: its commit message says the same in short. A question with no row
   needs one first, on the user's OK (step 7), since the file takes the row's
   number.
   - The choice and why, in the user's words, with any risk they accepted,
     and what was turned down.
   - For a safety decision, step 3's failure modes in full. Each "never"
     becomes a test, proposed in the test list.
   - The exact `ARCHITECTURE.md` edit, if a module's row, a module boundary,
     the tick's order or a never/always rule changes. The commit that builds it
     makes it.

   A decision that needs no code (a risk accepted, an option turned down) gets
   no file. The commit that removes its row says what was decided, why and
   what was turned down. Anything later work must respect, such as a clearance
   or a step for the operator, goes in the doc or backlog row that needs it.

   The file is committed, and edited in place while it's a plan. The pull request
   that builds it deletes it, and the commit message carries the short
   summary. A code comment says why only where someone would otherwise undo
   the choice by mistake. Rough work stays in `drafts/`.
6. **The glossary.** Each term the decision adds, rewords or removes: show
   the exact before and after, and edit only on the user's OK.
7. **The backlog**, under the one-writer rule (`CLAUDE.md`). The row now says
   to build the plan, and links it; it goes when the plan is built. A
   follow-up, or a question with no row that isn't built right away, gets a
   row on the user's OK: where it came from, when it's needed, and the next
   number after the highest ever used (check git history). Then add the
   decision to `docs/review-queue.md` ("Decisions").
8. **Report.** The files written, and the choices made while writing them,
   for the user to confirm (working rule 8).
9. **One explain-back question** about the decision, using only terms the
   user knows; define a new one briefly first. At most two parts, in
   concrete words, with the code it needs quoted in it (`CLAUDE.local.md`'s
   Teaching mode). If the answer is incomplete, say what's right and give one
   hint, then let the user try once more. The full answer comes after the
   second try. Ask it now only while Messages are under about 50k tokens;
   otherwise add it to `docs/review-queue.md` ("Explain-backs"), as
   `CLAUDE.local.md`'s "Deferred explain-backs" says.

## Rules this keeps

- The user decides. Nothing is settled silently, in the plan or anywhere
  else. Adding or changing a pillar is rare, and always the user's call.
- It writes no code. The code comes in its own change.
- No commit, push or pull request without the user's yes.
- It starts no session. Building the decision happens in this work session
  or through `/handoff`.
- Observations come only from the user or recorded data. A plan that rests
  on a field result cites its test log; it never states one of its own.
