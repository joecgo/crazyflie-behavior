# Architecture

How the parts fit together, and the rules every change keeps.

## Pillars

1. **Never drop the drone.** Unless the link is lost, a tick hangs or you hit
   the emergency stop, every way out ends in a landing.
2. **Safety has the final say.** The safety layer judges every command, and a
   missing or old reading counts as unsafe.
3. **One steady tick.** 20 Hz, and nothing inside a tick waits.
4. **Hardware behind an interface.** Behaviors never see cflib, so everything
   runs without a drone.
5. **Functional core, imperative shell.** Decisions are pure functions on
   frozen data. Only the outer layer sends, logs or keeps state.
6. **Log every failure.** Keep flying when it's safe, land when it isn't.
7. **Every flight can be replayed.** A run records what the drone knew, what was
   asked and what safety decided, so any decision can be checked afterwards.

Adding or changing a pillar is rare, and always the architect's call.

## Changing this file

It's edited in place, only when the architect asks, and only when a module's
row, a module boundary, the tick's order or a never/always rule changes. A
task that conflicts with it stops and asks first. Terms are the
[glossary](docs/glossary.md)'s.

**[fitness]** marks a rule that a fitness function in `tests/architecture/`
enforces. **(ADR-nnnn)** marks where a rule was decided.

## 1. Data flow

```text
 drone ══ radio ══► cflib's receive thread: log callbacks convert to SI and write
                                   │
                                   ▼
                     TelemetryBuffer (the only lock)
                                   │ copied once per tick
                                   ▼
 the tick's thread: the TickLoop calls one TickStep at 20 Hz
   1  take_snapshot(dt), get_flight_state()   → TickContext: both and the decision tuning, frozen
   2  SafetyLayer.pre_check(tick)             → if it fails: Land, and the flight is over
   3  update_take_off_and_landing(snapshot)   → every tick, after a failed pre-check too
   4  Behavior.decide(state, tick, refusals)  → a Decision; judge() answers each request in it
      if one is refused                       → drop the attempt, decide again from the same state
   5  TickLogger.write(attempts, messages)    → each refusal once per streak, the behavior's messages
   6  SafetyLayer.send(judged requests)       → the last attempt's, one command per command slot
      with a recorder: the snapshot, flight state, every attempt's requests and verdicts, and events
 after the tick step: the TickLoop measures the tick, then the recorder writes the tick's line with its timing
                                   │ DroneInterface: commands that don't block
                                   ▼
 drone ◄══ radio ══ the adapter: setpoints, high-level moves, parameters
```

The tick's order is fixed (ADR-0025, ADR-0026, ADR-0055, ADR-0129).
Telemetry flows one way, from the drone to a snapshot; commands flow one way,
from a command request through the safety layer to the drone. Nothing skips a
step.

## 2. Modules and what each owns

| Module, under `src/crazyflie_behavior/` | Owns |
|---|---|
| `geometry.py`, `snapshot.py` | The values every layer shares: `Vector3`, `Stamped`, the range readings, `DroneStatus`, `Snapshot`, all frozen (ADR-0018). Also `get_unusable_reason` and `is_value_usable`, the one check for a missing, stale or non-finite value (ADR-0124). |
| `flight_state.py` | `FlightState`: what our code remembers about the current flight beside the snapshot, facts only, with the take-off and landing phase, and the movement commands as they were sent. Its functions work out the next flight state, and judge one with the snapshot and the tuning: possibly flying, in the initial climb, taking off, landing, touched down, the final descent's time limit (ADR-0125, ADR-0132). |
| `reading_limits.py`, `take_off_and_landing_tuning.py` | The two tuning groups the safety layer and the drone package share: `ReadingLimits` and `TakeOffAndLandingTuning` (ADR-0115, ADR-0132). |
| `timing/clock.py` | `Clock`, with the real clock and the sim clock: the only source of time (ADR-0009). |
| `timing/tick_rate.py` | `TICK_RATE`, the ticks per second the tick loop runs at and the landing at disconnect passes at (ADR-0023, ADR-0105). |
| `tuning.py` | `TuningGroup`, the base of every tuning group, and the override range a tuning value may have (ADR-0115, ADR-0116). Each group is a frozen dataclass beside the code that uses it, built once at start-up and passed in. |
| `take_off_and_landing_events.py` | `TakeOffAndLandingEvent`: what take-off and landing reports to the tick step after the send, for the recording. Behaviors never see it (ADR-0121). |
| `log_helpers.py` | Helpers for log messages: `format_yes_or_no` puts a value into words (ADR-0100), and `Streak` tells when a repeating condition is new, for a line once per streak (ADR-0111). |
| `drone/interface.py` | `DroneInterface`, which every adapter implements (ADR-0008). |
| `drone/first_snapshot.py` | `@after_first_snapshot`, which makes each command raise before the first snapshot, in both adapters (ADR-0105). |
| `drone/telemetry_buffer.py` | The latest telemetry: written from any thread, and copied out as a snapshot at the start of each tick, or by `connect()` and `disconnect()`, which run outside the tick loop. Read no other way, apart from `connect()`'s check that every value has arrived. The only lock in the data path (ADR-0007, ADR-0104). |
| `drone/crazyflie/` | The Crazyflie adapter, the only code that imports cflib (ADR-0002), and inside it only `adapter.py`, `link.py`, `log_blocks.py` and `commands.py` (ADR-0093): the link, the log blocks, unit conversion, every send, and take-off and landing. Take-off and landing decides in pure functions, keeps the flight state until backlog #216, and sends every movement command and motor stop, so the flight state counts each one. It reaches no cflib and keeps pyright's strict mode (ADR-0093). It never blocks and reads neither the clock nor the telemetry buffer: it decides from the snapshots it's given (ADR-0104). The adapter's tuning groups are in `adapter_tuning.py` (ADR-0115). Crazyflie-only concepts stop here (ADR-0006). |
| `drone/fake_drone.py` | The mock adapter's fake drone, with the send methods `FlightCommands` lists: no physics, it follows each setpoint at once and flies each high-level move in a straight line, and models the firmware's setpoint timeout (ADR-0011, ADR-0118). |
| `drone/mock_adapter.py` | A fake drone behind the same interface and the same buffer, running the Crazyflie adapter's take-off and landing. It has no physics: it follows each setpoint at once and flies each high-level move in a straight line (ADR-0010, ADR-0011, ADR-0052, ADR-0118). |
| `safety/requests.py` | The command request types, `Verdict`, `JudgedRequest` (a request with its verdict), `Refusal`, `Attempt` (one attempt's judged requests), and `SafetyRule`, the safety rules' names. A behavior may import this module, `limits.py` and `tick_context.py`, and nothing else from `safety/` (ADR-0132). |
| `safety/limits.py`, `safety/tick_context.py` | `DecisionTuning`: the three tuning groups a tick decides with, `SafetyTuning` and the two shared ones. `TickContext`: one tick's snapshot, flight state and decision tuning, frozen (ADR-0132). |
| `safety/rules.py` | The rules of the safety pre-check and of each command request, as rule lists, and `judge`, which answers a request with a verdict. Each rule takes the tick context, except the flight box rule, which takes the move's target and the safety tuning. It only decides: it sends, logs and keeps nothing (ADR-0124, ADR-0130). |
| `safety/safety_layer.py` | Acts on the rules' answers: the flight end and the sending of commands, one per command slot (ADR-0025, ADR-0030, ADR-0133). |
| `behaviors/` | Decisions: a tick context in, command requests out, by a pure function on a frozen object (ADR-0128). Each is a state machine (ADR-0036); a field-test behavior states its failure rule (ADR-0033). `behavior.py` has what they share: `Behavior`, `Decision` and `LogMessage`. |
| `loop/tick_loop.py` | Keeping time, and nothing else: due times, measurements, the hang watchdog, stop requests (ADR-0024, ADR-0026). |
| `loop/decision_loop.py` | The decision loop, as one pure function: a behavior decides, every request is judged, and it decides again with the refusals so far, until all are approved or the attempt limit is reached. It returns every attempt, the decision to act on, and the error if the behavior raised one (ADR-0128). |
| `loop/tick_logger.py` | A tick's log messages, written just before the send: each refusal once per streak, and the behavior's messages. It keeps only which refusals held last tick (ADR-0129). |
| `loop/tick_step.py` | The order of one tick. It keeps the behavior's state and last status between ticks. |
| `recording/` | A recording's format and reading it back (`encoding.py`), and the recorder (`recorder.py`): one JSON Lines file per run, written on the tick's thread. An error stops the recording, never the flight (ADR-0034, ADR-0087, ADR-0088). |
| `programs/` | Putting it together: the clock, the drone, the safety layer, the behavior and the loop; the run's tuning groups, after any `--set` tuning overrides, logged and recorded (ADR-0115, ADR-0116); logging; the interrupt signal; exit codes (ADR-0028). `faults/` holds the fault drones, for the test programs a fitness function lists (ADR-0041, ADR-0112). |
| `tools/` (repository root) | Standalone scripts that may use cflib. `src/` never imports them (ADR-0002). |
| `analysis/` (repository root) | Scripts whose numbers or charts a committed doc cites. They read committed recordings only. `src/` never imports them, and they never import cflib (ADR-0092). |

### When to split a module

Size is not a reason: one module doing many related things is fine when its
parts share state, dependencies and reasons to change, because splitting them
only adds interfaces to pass that state through. Size is only a stand-in for
the properties below (ADR-0074). Split a part out when any of these is true
of it:

1. **It needs fewer dependencies than the file.** The take-off and landing
   logic needs no cflib, but it sat in a file that imports cflib, so it could
   only run with cflib present, until ADR-0093 moved it out. This one is
   checkable by the import fitness tests.
2. **Another module needs it.** The mock adapter runs the Crazyflie
   adapter's take-off and landing code (ADR-0118), which it could not do
   while the code sat inside `CrazyflieAdapter`.
3. **It runs on a different thread.** Code called from cflib callbacks and
   code called from the tick should not share a file's worth of private state.
   Putting the cross-thread part in one small module makes what crosses the
   thread visible.
4. **It has its own state and invariants.** If the rest of the file touches
   that state through only a few calls, it is already a separate thing. The
   take-off and landing phase was like this until it moved into the flight
   state.
5. **It changes for a different reason.** A cflib or firmware update changes
   the link and log-block code, while a field test changes landing tuning.

Don't split when the parts share most of their state and the split would
mostly create wide interfaces. By review: no fitness function.

## 3. Boundaries and contracts

| Boundary | Contract | Rules |
|---|---|---|
| Behavior to safety layer, through the tick step | `Behavior.start_state`. `Behavior.decide(state, tick, refusals) -> Decision`: its status (running, succeeded or failed; the tick step sets interrupted when the flight end cuts it off; ADR-0122), its next state, at most one request per command slot, an estimate reset and its log messages (ADR-0128, ADR-0133). | `decide` is pure and may run several times in a tick, each time from the tick's original state and the same tick context. A behavior holds no drone, clock, logger or safety layer, and nothing that changes. Requests are frozen records in SI units and the world frame. A verdict is approved, clamped (with the move as sent) or refused (with every broken rule's name and message). One refusal throws the whole attempt away, and the behavior decides again. The tick step keeps the last status for the program's exit code. An error in `decide` comes back as a value: the tick step logs and records the attempts before it, then raises it. |
| Safety layer to drone | `DroneInterface`: `arm`, `disarm`, `take_off`, `land`, `set_velocity`, `move_to`, `hover`, `emergency_stop`, `reset_estimate`, `chirp`, `play_tone`, `silence`. | A command starts an action and returns; what happened shows in later snapshots (ADR-0003, ADR-0008). Exceptions are for bugs and broken connections, never for a refusal: a lost link raises at the tick's next snapshot (ADR-0084, ADR-0086). |
| Tick step to safety layer | `pre_check(TickContext) -> bool` (behaviors may run). `judge(request, tick) -> Verdict`, a pure function. `send(judged_requests)`. | One frozen tick context per tick, with the run's decision tuning. The pre-check and every request in the tick are judged on it (ADR-0132). `send` gets the last attempt's requests, each with its verdict, and raises on a refused one. The first `send` after a flight end has a land in the movement's place (ADR-0083). |
| Tick step to tick logger | `TickLogger.write(attempts, log_messages)`. | On every tick, before the send: also after a failed pre-check, or when the behavior raised. It never raises, and nothing in a tick reads from it (ADR-0129). |
| Tick step to drone | `take_snapshot(dt) -> Snapshot`. `get_flight_state() -> FlightState`. `update_take_off_and_landing(snapshot)`. | The first only copies. The second is read before anything the tick sends, so the tick's decisions and its recording see the same one. The third moves a take-off or landing on by one tick (ADR-0055), and keeps the snapshot the tick's commands decide from: every command but the emergency stop raises before the first update after `connect()` (ADR-0104). |
| Program to drone | `connect()`, `disconnect()`. | The only calls that may block. `connect()` has time limits and returns with every telemetry value present (ADR-0029, ADR-0031). `disconnect()` lands a drone that is possibly flying (ADR-0038), except after a lost link; when its own landing raises with the link up, it sends the last-resort landing (ADR-0084). |
| Drone to every layer | `Snapshot`. | Read-only. Each telemetry value is `Stamped` with its arrival time and the drone's, and is `None` until it first arrives. It holds nothing from an earlier snapshot (ADR-0132) but the previous battery reading (ADR-0069), until backlog #216. Its `time` is read after the copy (ADR-0046). |
| cflib's thread to the tick's | `TelemetryBuffer`: its writers and `make_snapshot()`. | Values that arrive together are written together, so no snapshot mixes two samples (ADR-0007, ADR-0021). |
| Tick loop to tick step | `TickStep.run(time, dt) -> bool` (done). `TickStep.request_stop()`, abstract. | The loop knows nothing else about a tick (ADR-0026). It calls `request_stop()` once, on the tick's thread, when it first sees a stop request, then ticks until `run()` reports done (ADR-0083). |
| Tick step to recorder | `record_tick(snapshot, flight_state, attempts, events, take_off_and_landing_events, flight_end_reason)`. The events are `SafetyLayer.events_this_tick`. | Once the send is done, or after an error part way. `attempts` holds every attempt's judged requests, also of those thrown away (ADR-0128). The recorder never raises (ADR-0088). |
| Tick loop to recorder | `on_tick_measured(lateness, work_time)`, optional. | On the tick's thread, after the work time is measured, so the write's own time shows as the next tick's lateness (ADR-0088). |
| Any thread to tick loop | `TickLoop.request_stop()`. | Safe from any thread. In a program with a safety layer it sets the flight end, so a flying drone lands inside the loop before the program's `disconnect()`; later interrupt signals are ignored (ADR-0026, ADR-0083). |
| Everything to time | `Clock.now()`, `Clock.sleep_until()`. | Injected, never read from the system directly (ADR-0009). |

Only project types cross a boundary. No cflib object, `dict` of raw values or
untyped value does (ADR-0004). Inside the Crazyflie adapter, only its modules
that import cflib pass cflib objects to each other (ADR-0093).

## 4. Dependency rules

Imports point one way: programs, then the loop, behaviors and the safety
layer, then the drone, then the shared values.

| Module | May import, from the project |
|---|---|
| `geometry.py`, `log_helpers.py` (ADR-0100), `tuning.py` (ADR-0115), `timing/clock.py`, `timing/tick_rate.py`, `drone/first_snapshot.py` (ADR-0105), `take_off_and_landing_events.py` (ADR-0121) | nothing **[fitness]** |
| `snapshot.py`, `safety/requests.py` | `geometry` |
| `reading_limits.py`, `take_off_and_landing_tuning.py` | `tuning` |
| `flight_state.py` | `geometry`, `snapshot`, `reading_limits`, `take_off_and_landing_tuning` |
| `drone/interface.py` | `geometry`, `snapshot`, `flight_state`, `take_off_and_landing_events` |
| `drone/telemetry_buffer.py` | `geometry`, `snapshot`, `timing.clock` |
| `drone/crazyflie/` | the rows above, its own modules, and cflib |
| `drone/fake_drone.py` | `geometry` **[fitness]** |
| `drone/mock_adapter.py` | the same rows, `drone.fake_drone`, and from `drone/crazyflie/` only `take_off_and_landing.py`, which it runs (ADR-0118). **[fitness]** |
| `safety/limits.py` | `tuning`, `reading_limits`, `take_off_and_landing_tuning`, `geometry` |
| `safety/tick_context.py` | `safety.limits`, `snapshot`, `flight_state` |
| `safety/rules.py` | `safety.requests`, `safety.limits`, `safety.tick_context`, `snapshot`, `flight_state`, `geometry`, `reading_limits` **[fitness]** |
| `safety/safety_layer.py` | `safety.requests`, `safety.rules`, `safety.tick_context`, `drone.interface` |
| `behaviors/` | `safety.requests`, `safety.limits`, `safety.tick_context` (ADR-0132), `snapshot`, `geometry`, `tuning`, other behaviors; never `take_off_and_landing_events` (ADR-0121) **[fitness]** |
| `recording/` | `snapshot`, `flight_state`, `geometry`, `safety`, `take_off_and_landing_events` (ADR-0121) |
| `loop/tick_loop.py` | `timing.clock`, `timing.tick_rate` |
| `loop/decision_loop.py` | `behaviors.behavior`, `safety.requests`, `safety.rules`, `safety.tick_context` **[fitness]** |
| `loop/tick_logger.py` | `behaviors.behavior`, `safety.requests` |
| `loop/tick_step.py` | `loop.tick_loop`, `loop.decision_loop`, `loop.tick_logger`, `behaviors.behavior`, `safety`, `drone.interface`, `recording`, `tuning` |
| `programs/` | anything in `src/` |

Forbidden:

1. cflib anywhere but `tools/` and four modules in `drone/crazyflie/`:
   `adapter.py`, `link.py`, `log_blocks.py` and `commands.py`; or reached by
   take-off and landing through another module (ADR-0002, ADR-0093).
   **[fitness]**
2. `tools/` or `analysis/` from `src/` (ADR-0002, ADR-0092). **[fitness]**
3. In a behavior: the drone package (ADR-0002); anything in `safety/` but
   `requests.py`, `limits.py` and `tick_context.py` (ADR-0132); a clock,
   meaning `time`, `datetime` or `timing/` (ADR-0009); `logging`, since its
   messages go in its decision (ADR-0129). **[fitness]**, all four.
4. `judge` called from anywhere but `loop/decision_loop.py`, or the safety
   layer's `send` from anywhere but `loop/tick_step.py`. **[fitness]**, both.
   Also a drone command called from outside `safety/safety_layer.py` and
   `drone/` (ADR-0008, ADR-0030, ADR-0130). **[fitness]** Two exceptions to
   that: fault drones in `programs/faults/` pass commands on unchanged
   (ADR-0041, ADR-0112), and the kill switch: KILL in the field test app,
   then `tools/emergency_stop.py` (ADR-0120).
5. In `loop/tick_loop.py`: any project code but the clock (ADR-0026).
   **[fitness]**
6. `programs/faults/` imported by anything but its own modules and the listed
   programs the fitness function lists (ADR-0041, ADR-0112); a take-over asked for by anything but the rescue landing
   program (ADR-0038). **[fitness]**, both.
7. A dataclass that isn't frozen with slots (ADR-0018), or a behavior class
   that isn't a dataclass (ADR-0128). **[fitness]**, both.
8. A clock in the safety layer (ADR-0030). By review: no fitness function.
9. `safety/`, `behaviors/`, `loop/` or `programs/` from `drone/`; `behaviors/`,
   `loop/` or `programs/` from `safety/` (ADR-0008). **[fitness]**, both.
10. `recording/` or `loop/tick_logger.py` imported by anything but the tick
    steps and the programs (ADR-0088, ADR-0129), or `recording/` importing
    more than its row above (ADR-0088). **[fitness]**, all three.
11. In the drone package: `time` or `datetime`, so the clock is its only way
    to read time (ADR-0009, ADR-0104). **[fitness]**
12. A mock adapter command that calls take-off and landing differently from
    the Crazyflie adapter's: each drone interface method but `connect()` and
    `disconnect()` uses the same set of members of `TakeOffAndLanding` in
    both, not counting reads of the latest snapshot (ADR-0118). **[fitness]**
13. A movement command or motor stop sent by anything but take-off and
    landing, except the last-resort landing: the flight state wouldn't count
    it. **[fitness]**
14. A layer imported by a module beside the packages, such as
    `flight_state.py`: every layer uses those. **[fitness]**

## 5. Timing and threads

- **Tick rate:** 20 Hz, `TICK_RATE` (ADR-0023). Each due time is the previous
  one plus a tick period. After an overrun the next tick starts at once, and
  missed ticks are never caught up (ADR-0024).
- **Hangs:** a tick longer than the tick group's `hang_timeout` writes every thread's stack
  trace to the log. It only reports (ADR-0026, backlog #26).
- **Telemetry periods** are matched to their sources: the state block and the
  down range faster than a tick, the Multi-ranger at the firmware's 10 Hz,
  the battery once a second (ADR-0021, ADR-0022, ADR-0023).
- **The firmware's setpoint timeout:** it stops following a setpoint stream
  that goes quiet for about 0.5 s and cuts the motors after about 2 s
  (ADR-0011). So whatever streams setpoints is fed on every tick, and nothing
  in a tick may wait.
- **No waiting:** no sleep, wait or blocking read in a tick, a command or a
  cflib callback (ADR-0003). **[fitness]** for the Crazyflie adapter: its
  sleeps, waits and joins are reached only from `connect()` and
  `disconnect()` (ADR-0093). Known exception: a cflib send can wait up to
  2 s during radio trouble (ADR-0027).
- **Threads:** the tick's thread, which is the main thread and runs the
  signal handler; cflib's receive thread, where a callback converts, writes
  and returns; cflib's own radio and parameter threads; helper threads only
  while connecting and closing the link (ADR-0029, ADR-0114). Telemetry
  crosses threads through the telemetry buffer. Four kinds of value cross
  outside it, each set by a cflib callback and read by the adapter: the
  latest status flags and image quality, the thrust base's and velocity
  cap's confirmations and the lost link's message. `request_stop()` is the
  only call into the loop from another thread.
- **Time:** behaviors and the safety layer take time from the snapshot
  (ADR-0009, ADR-0030, ADR-0046). Only programs, the tick loop and the drone
  package hold a clock. In the drone package, commands and the take-off and
  landing update take time from the tick's snapshot too, and the clock is
  read only where listed: the arrival stamps, the snapshot's own time, the
  mock's fake drone, and the waits of `connect()` and `disconnect()`
  (ADR-0104). **[fitness]** A value is stale when its age is over the
  reader's limit, counted from its arrival.
- **Logging:** log-file writes run on the caller's thread (ADR-0028). Console
  output runs on a background thread (ADR-0035). A command is logged right
  before the call that sends it, so its line survives a hang; a tick's
  refusals and its behavior's messages go through the tick logger (ADR-0129).
- **Recording:** one write and a flush per tick, on the tick's thread, after
  the tick's work time is measured (ADR-0088).

## 6. Safety: never and always

**Never:**

- A command request reaches the drone unjudged (ADR-0025).
- A request from an attempt that was thrown away is sent, or its state kept
  (ADR-0128).
- An error in the tick logger stops a send (ADR-0129).
- A behavior runs on a tick whose safety pre-check failed, or on any tick
  after it: a failed pre-check ends the flight for good (ADR-0030). So does
  any flight end: a stop request, or a behavior done while the drone is possibly
  flying (ADR-0083).
- The tick step reports done while the drone is possibly flying (ADR-0083).
- A missing, stale or non-finite value counts as safe (ADR-0030, ADR-0110).
  The one exception: the previous battery voltage counts whatever its age
  (ADR-0069).
- The motors stop before the down range confirms touchdown or the final
  descent's time limit runs out (ADR-0012, ADR-0019), except in the
  last-resort landing (ADR-0084).
- cflib's `close_link()` is called on a drone that is possibly flying: it sends
  zero thrust first (ADR-0038).
- An estimate reset, a new thrust base or a new velocity cap goes to a drone
  that is possibly flying (ADR-0054, ADR-0061, ADR-0126).
- Fault injection or a take-over is reachable from a game program (ADR-0038,
  ADR-0041). **[fitness]**
- An interrupt signal cuts a landing short (ADR-0026).
- The last-resort landing runs while our landing still works, or reads what
  failed it; a lost link is logged as a landing, or the run exits 0 after
  one (ADR-0084).

**Always:**

- The safety pre-check runs before behaviors, on every tick, on that tick's
  context (ADR-0025, ADR-0132).
- At the attempt limit, the behavior ends failed and nothing it asked for on
  that tick is sent. A drone that is possibly flying then lands (ADR-0083,
  ADR-0128).
- `update_take_off_and_landing` runs on every tick, after the pre-check,
  failed or not (ADR-0055).
- Every way out of the tick loop but a hang ends in `disconnect()`, which
  lands a drone that is possibly flying (ADR-0026), unless the link is lost
  (ADR-0084).
- After a flight end, the tick loop keeps ticking until the drone is down;
  60 s on, an error hands the landing to `disconnect()` (ADR-0083).
- A drone whose link is up gets some landing command after any error: the
  last-resort landing when ours raises (ADR-0084).
- Unsure whether the drone is flying, the code says it is (ADR-0039).
- Connecting refuses a drone that's already flying; only the rescue landing
  takes one over (ADR-0038).
- A failure is logged. The code carries on when that's safe and fails safe
  when it isn't (ADR-0020).
