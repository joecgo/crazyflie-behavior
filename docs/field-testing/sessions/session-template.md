# YYYY-MM-DD-{milestone}-{session#}

A session is one trip with one or more field tests, flown in order. Each
field test has its own log in [`../field-tests/`](../field-tests/).

- **Milestone:** {milestone}, session {#}
- **Environment:** [{environment}](../environments/{environment}.md), {location}, {lighting setup}

## Plan
*Written before flying. The tests in order, each linked to its log.*

1. [{test}](../field-tests/YYYY-MM-DD-{milestone}-{session#}-{test-name}.md)

## Before the session
*Done at the desk, not at the session. If any code changes after these runs, run them again.
The field test app's Run all mocks runs them in one go and ticks each that exits 0.*

- [ ] Mock adapter run of each test's program passed:
  - [ ] `{program command, without --crazyflie}`

## Results
*From the operator or the recordings, never from an AI. One line per test: passed, failed or not flown.*

## Next session
*What the results decide: another session, or the milestone is done.*
