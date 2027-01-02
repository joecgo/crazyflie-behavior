# Coding style

Only what tools can't check. Formatting and lint rules come from **ruff**, and
types are checked by **pyright** in strict mode. Both run in continuous integration
([ADR-0004](decisions/0004-strict-typing-ruff-and-units-in-names.md)).

## Types

- **Every function is fully typed**: parameters and return type, including
  `-> None`.
- **"May be missing" is `X | None`**, never a sentinel value like `-1` or `0`.
  A range sensor with nothing in range returns `None`, not `8.0`.
- **No anonymous shapes.** Don't return `list[list[str]]`,
  `tuple[float, float, float]` or `dict[str, float]` to mean a structured
  thing. Name it:
  - `NamedTuple` for small immutable values (`FoundDrone(uri, description)`)
  - `dataclass` for richer data (state snapshots, configs), always
    `frozen=True, slots=True` ([ADR-0018](decisions/0018-frozen-dataclasses-with-slots.md)).
    State that changes over time lives in an ordinary class, which holds it
    as one frozen object and replaces it ("Patterns to avoid", below).
- **Modern syntax** (Python 3.12): `list[str]`, `int | None`, not `List[str]`
  or `Optional[int]`.
- **In a `match`, check the type and read the fields from the object:**
  `case Refused():`, then `verdict.broken_rules`, not
  `case Refused(broken_rules=broken_rules):`. Only take a field out in the
  pattern to check what's inside it.

## Units

([ADR-0004](decisions/0004-strict-typing-ruff-and-units-in-names.md))

**Everything is SI internally:** meters, seconds, meters per second, hertz,
volts, radians. The Crazyflie adapter converts cflib's millimeters and degrees
at the boundary.

1. **SI values get no suffix:** `height`, `distance`, `dt`, `timeout`,
   `speed`, `tick_rate`, `battery_voltage`.
2. **Non-SI values always get a suffix:**

   | Suffix | Unit | Example |
   |---|---|---|
   | `_mm` | millimeters | `range_mm` (raw cflib value, adapter only) |
   | `_cm` | centimeters | `margin_cm` |
   | `_ms` | milliseconds | `period_ms` (cflib log periods) |

3. **Angles always get a suffix**, even in SI: `yaw_rad`, `heading_deg`.
   Math uses `_rad`. Logs and debug output may show `_deg`, converted at the
   point of display.

Unitless values (counts, ratios, flags) get no suffix.

## Time

**Anything called from a tick's update takes "now" from that tick's
snapshot, including its helpers.** Every decision in a tick then sees the
same time, and replaying a recorded snapshot gives the same result. Pass the
snapshot down; don't also pass a separate `now`.

The clock is only for stamping arriving data, blocking waits, measuring
durations, and commands that have no snapshot.

## Names

- Use **glossary terms** exactly (`docs/glossary.md`), and never a term's
  word for something else. A concept without a glossary term gets one
  proposed before it's named in code. So does each new class, module or other
  object the docs talk about by name (the fake drone): it needs a row of its
  own.
- **Name things after what they hold**, not how or when they were obtained:
  `available_drones`, not `found` or `result`; `position_estimate`, not
  `latest`. Nor after its type or storage (`bitfield`, `data`). Local variables
  too: a short function is still read by someone who doesn't know what was
  fetched two lines up.
- **Reason, rule, or message.** A *reason* or *rule* is a
  machine-comparable value, such as an enum, code or ID, that says why
  something happened or which constraint fired: `FlightEndReason.STOP_REQUEST`,
  or `SafetyRule.LOW_BATTERY`. A *message* is
  text that tells a person what happened, such as a refused verdict's
  "the drone isn't armed". A value or function that holds or returns text
  is named for a message (or *detail* for developer-only context), and code
  doesn't branch on a message's text. A log or JSON key at a boundary
  follows this rule too: name the key `message`, or record the code under
  `reason` or `rule` beside the `message`.
- **A function does one thing, and its name says what.** A function that
  does two things is split, each part named for its own. A query such as
  `take_snapshot` or `is_flying` returns an answer and changes nothing. A
  function that sends commands or changes state says so in its name. Work
  that has to run every tick gets its own call, decided like any interface
  change, not hidden in a function that already runs each tick.
- **A function's name starts with a verb** for what it does or, if it
  changes nothing, for the value it returns (the UE coding standard).
  The verb comes from the list below where one fits; a domain verb,
  such as `send` or `decode_`, is fine too, and Joe checks names
  in his code reviews. A name that already says its action, such as
  `take_snapshot`, `emergency_stop` or `connect`, keeps it. A property
  is read like a field, so it's named after what it holds; so is a
  classmethod that builds its class's value, such as `RangeReading.at_distance`,
  read with its class, and a clock's `now()`. A context manager or a
  decorator is read after `with` or `@`, so it's named after the state it
  holds, such as `quick_edit_off`. A method that overrides a library's
  keeps the library's name.
  A verb says what the function itself does, not what the drone or the
  behavior does because of it. A function that only returns a request or a
  decision is named for that value. One that returns a changed copy of what
  it's given may use the verb for the change, such as `start_phase`.

  Verbs for function names:
  - **Reading and questions:** `get_` reads a value, or picks one from
    what it holds or is given, with no math beyond a check. It may also pick
    the answer and have other functions build it, such as
    `get_climb_progress`. `is_`, `has_`, `can_` and `should_` ask a yes-or-no
    question (the next bullet).
  - **Text:** `format_` puts values into the text that shows them.
  - **Math and search:** `compute_` or `calculate_` derives a value from
    its inputs; `find_` searches and returns a match, often None;
    `query_` runs a structured check against data.
  - **Making:** `create_` makes a new resource, such as a cflib log
    block; `make_` builds a value or a small struct from its parts;
    `build_` assembles a structure from many pieces or rules; `init_` or
    `initialize_` sets up state after construction.
  - **Changing state:** `set_`; `reset_` or `clear_`; `add_` or
    `remove_`; `enable_`, `disable_`, `activate_` or `deactivate_`;
    `start_`, `stop_`, `begin_` or `end_`; `tick` or `update_`; `apply_`,
    `execute_` or `trigger_`.
  - **Callbacks:** `on_<event>`. Not `handle_` or `process_`, which the
    UE standard calls ambiguous.
- **A bool reads as a yes-or-no question,** whether it's a function's
  answer, a variable, an attribute or a parameter: `is_finite`, `has_failed`,
  `_is_hovering`, `is_take_off_log_enabled`. A function that does work and
  returns a bool, such as `tick`, keeps its verb. A parameter that mirrors
  cflib's (`linear`) keeps cflib's name.
- **Name what the code receives, not the raw input that usually sends it:**
  the interrupt signal, not Ctrl+C; a command, not its key. Only instructions
  for the operator name the key to press.
- **A name can leave detail to its docstring.** A small gap between a name
  and what its code does is fine when the docstring explains it:
  `is_possibly_flying` is true from the moment a take-off is sent, and its
  docstring says so.
  Rename for a Names rule a name breaks, not for detail its docstring gives.
- **Full words, not abbreviations:** `crazyflie`, not `cf`; `reading`, not
  `rdg`. Standard abbreviations are fine: unit suffixes (`_ms`, `_mm`,
  `_rad`), and well-known ones such as `dt`, `uri` and `id`. Names that
  come from cflib's API (`SyncCrazyflie.cf`) stay as cflib spells them.
- Python naming: `snake_case` for functions, variables and modules,
  `PascalCase` for classes, `UPPER_SNAKE_CASE` for constants. A leading `_`
  marks something private to its module or class. Tests follow this too: they
  use only public names, so private code can change without breaking them.
  The exception is the architecture tests, which list some private functions
  by name.

## Questions about a frozen data class

- **A frozen data class holds facts.** A property on one only reads or combines
  its own fields, as `SafetyTuning.take_off_battery_voltage` does. A judgment
  is a free function.
- **Several arguments from one tick:** add a function that takes the tick
  context, named with `_this_tick`, not an `@overload`:
  `is_possibly_flying_this_tick(tick)`.
- **One argument:** call the function directly:
  `is_in_initial_climb(tick.flight_state)`.

## Grouping parameters into a frozen dataclass

Group arguments into a frozen dataclass, such as `TickStepRecord`, when they
are one cohesive concept or cross a boundary together, not just to shorten a
parameter list.

- **Group them when:**
  - **The bundle travels unchanged through two or more layers.** Adding or
    removing a field then changes no signatures on the way.
  - **It names a real domain concept.** Prefer a specific name
    (`TickStepRecord`: what happened during one tick step) over a generic
    one such as `Inputs`. If no better name fits, check whether the fields
    belong together.
  - **It keeps a boundary's signature stable.** With a tick's read-only facts
    in one frozen object, a `Protocol` or a top-level pure decision function
    (`decide(state, inputs) -> Decision`) stays the same as its callers change.
- **Leave them flat when:**
  - **Callers or helpers use different parts.** If a dataclass has six fields
    and each helper reads one or two, it hides what each depends on, and a
    test has to build a dummy object to pass one value.
  - **There's only one call site.** Four or five arguments passed once read
    more easily flat than as a dataclass that's unpacked right away.
- **Boundaries and leaf helpers.** Keep grouped objects at the top-level phase
  and behavior boundaries, and as return and record types. Pass a leaf helper
  only the fields it needs, so what it depends on is plain and easy to test.
- **Exception: functions that share one signature.** When code calls a set of
  functions the same way, such as looping over a list of them, they all take
  the same grouped object, even if each reads only part of it. The rules in a
  rule list are an example.

## Strings in JSON encoding and decoding

For a module that both encodes and decodes a JSON format, such as
`recording/encoding.py`:

- **Keep as string literals:**
  - **Field names** (`"arrival_time"`). They match the dataclass's field
    names, and as literals they show the JSON's shape where it's written.
    `_get_fields` and the round-trip tests catch a mismatch.
  - **Tags only that module uses:** a line's `"kind"` (`"header"`, `"tick"`)
    and a command's `"type"` (`"take_off"`), covered by round-trip tests.
- **Use a shared constant or mapping:**
  - **The strings for floats that aren't finite** (`"nan"`, `"inf"`,
    `"-inf"`), which encoding and decoding share.
  - **Enum names in the format,** in a module-level dict such as
    `_FLIGHT_END_REASONS`, so they don't change with the enum's own text.
    `SafetyRule` is the exception: its values are the recorded names, so a
    new rule needs no new format version (ADR-0131).
  - **A tag other code matches on.** Make it a constant only once code outside
    the module, such as a converter or an analysis script, compares the raw
    string instead of calling a `decode_` function.

## The cflib boundary

- Only the Crazyflie adapter imports `cflib`
  ([ADR-0002](decisions/0002-behavior-depends-only-on-drone-interface.md)),
  plus diagnostic scripts in `tools/`. Those run in basic mode, type their own
  functions, and annotate raw cflib values where they enter
  (`available_drones: list[list[str]] = cflib.crtp.scan_interfaces()`).
- Its modules that import cflib run pyright in **basic** mode and convert
  every untyped cflib value into a typed project type before handing it on.
  Its other modules import no cflib and stay strict
  ([ADR-0093](decisions/0093-the-crazyflie-adapter-splits-into-parts-with-take-off-and-landing-free-of-cflib.md)).
- Type-check suppressions are allowed **only** in the modules that import
  cflib, always scoped to one rule and with a reason:
  `# pyright: ignore[reportUnknownMemberType]  # cflib is untyped`.

## Module boundaries

[ARCHITECTURE.md](../ARCHITECTURE.md) lists the boundaries and what crosses
each.

- **Only project types cross a boundary:** the frozen records in
  `snapshot.py`, `flight_state.py`, `geometry.py`, `drone_commands.py` and
  `safety/requests.py`, and the interfaces.
  Never a cflib object, a `dict` of raw values or an untyped value.
- **Convert where data enters.** The module that receives outside data (a log
  packet, a parameter, a command-line option) turns it into a project type,
  in SI units, before handing it on.
- **A refusal is a value, not an exception.** A request the safety layer or
  the drone won't carry out comes back as a verdict, or shows in a later
  snapshot. Exceptions are for bugs and broken connections. One raised in a
  tick isn't caught there: it rises to the program, which lands and logs it
  ([ADR-0026](decisions/0026-tick-loop-calls-one-tick-step.md)).
- **A check every call needs goes in one place.** Put a check that a whole
  kind of method needs (every command needs the link up) in one place on
  every call's path, such as `take_snapshot()`: every tick starts with it,
  before it sends a command
  ([ADR-0086](decisions/0086-a-lost-link-raises-at-the-next-snapshot.md)).
  A copy at the top of each method is easy to forget in the next one. Where
  one place won't do, a test must fail for a method without the check: it
  gets its list of methods from the class, not from a list written by hand.
- **A helper two modules need goes in one shared module,** never a copy in
  each. Move it there as soon as a second module is about to need it. A
  module of helper functions ends in `helpers`, after its one job
  (`log_helpers.py`), never a catch-all such as `utils.py`, so unrelated
  helpers don't collect in it. Give it its rows in `ARCHITECTURE.md`: what
  it owns, and what it may import
  ([ADR-0100](decisions/0100-a-helper-two-modules-need-goes-in-one-helpers-module-named-for-its-job.md)).
- **No global data.** Data that changes belongs to a class: a field of the
  object that uses it, or a `ClassVar` only when the whole program must share
  it. A module level holds constants, its `logger`, classes and functions. A
  helper that keeps no data needn't be in a class.

## Docstrings and comments

- **Public classes and functions** get a docstring: one line saying what it
  does, plus units, frames or threading notes when relevant.
- **Comments explain *why***, not what the next line does. A good comment
  records a non-obvious constraint ("cflib callbacks run on its receive
  thread, so only copy data here").
- **Everyday words keep their everyday sense.** A word in its ordinary
  English meaning (run, arm, link, part, hold, drone time) needs no glossary
  row, and neither does a word only one docstring uses and explains. Where a
  glossary term says the same thing, use it: the tick period, not a tick's
  length. A word the code defines for itself keeps its meaning: a step in
  `time_limit.py` is a piece of work that can be abandoned, not just a call.
- **A comment describes the code it's on.** A fact another module or the
  glossary owns gets a pointer there, not a copy that can go stale.
- **Name both places in a contrast.** A comment that contrasts with another
  place names both ("on the queue's handler, not the console's"), not "here".
  Words such as "here", "this" and "above" are fine only when the code they
  sit on makes the meaning clear.
- **Sources go in the facts register**
  ([`verified-facts.md`](verified-facts.md)), not the code. Check a claim about
  the firmware or a library before writing it; the docstring stays short.
- **Log and console messages are short:** one plain sentence saying what
  happened, plus what the operator should do, if anything. No reasons in
  parentheses and no lists of cases: the why goes in a comment beside the call.
  Write for the operator glancing at the console mid-flight, and always say the
  outcome (failed, not confirmed, refused). The exception is an emergency
  tool's instructions to the operator (`tools/emergency_stop.py`): there, what
  to do next is worth the extra sentences. Each outcome a test log needs
  (touchdown confirmed, motors stopped) logs its own line, success included.
- **Write what stays true.** Docstrings, comments and messages describe what
  the code does, not where the project is: no milestone names (First flight)
  unless the code exists only for that milestone, such as its field-test
  programs. Name a constant instead of quoting its value ("one tick period",
  not "0.05 s at 20 Hz"). Wording that will go out of date ("not built yet",
  "until the speed envelope exists") starts with `TODO:`, so one search finds
  every spot to come back to. An assumption to check in a field test is marked
  VERIFY.
- **One source for every value.** A value that follows from another (a period
  from a rate, a limit from a size) is computed from it or passed in, never
  copied, even with a test keeping the copy equal. If the import would cross a
  module boundary, raise it as a design decision instead of copying. The
  exception is a script whose independence is the point:
  `tools/emergency_stop.py` imports no project code, so a bug elsewhere can't
  stop it, and copies the adapter's default URI with a test keeping the two
  equal. Files that can't import a value, such as PyCharm's run configurations,
  are kept equal by a test too.
- **One definition for every limit,** compared the same way everywhere. A
  message about it says which side the value must be on.
- **Avoid redundant constant aliases.** Do not assign an existing constant or
  Enum member (such as `logging.INFO` or `HTTPStatus.OK`) to a new
  module-level constant if it is only used once. Pass the original symbol
  directly. Only extract a single-use value into a module-level constant when
  replacing a raw literal (like a magic number, regex, or format string) or
  when defining a fallback default for external configuration.

## Tests

[Choosing what to test](choosing-what-to-test.md) has the rules.

## Patterns to avoid

Shapes this project has moved away from, each with the better one and where
it was found.

- **A base class of our own.** It ties every class built on it to one type, and
  its callers to everything it has. Pass a function when that's all the caller
  needs. Use a frozen dataclass of functions when something swaps one (the
  drone interface), and a `Protocol` beside its caller when classes keep state
  (the tick steps, the clock).
- **The same guard call at the top of many methods.** A call made only to
  raise, repeated at the start of each method, reads like a line that does
  nothing, and a new method can leave it out. Check once where every call
  already passes, as a lost link raises at the tick's snapshot and not in
  every command ([ADR-0086](decisions/0086-a-lost-link-raises-at-the-next-snapshot.md)),
  or declare the rule on each method with a decorator and a fitness function
  that checks it's there, as `@after_first_snapshot` did until every command
  went through one `send()`
  ([ADR-0105](decisions/0105-commands-declare-the-first-snapshot-rule-with-a-decorator-and-disconnects-waits-measure-dt.md)).
- **A division by a value that can be 0.** A duration, a speed, a count or
  a tuning value can be 0 (a tuning change, a test's tuning, an empty list),
  and the division then raises in the middle of a tick, far from the cause.
  Refuse it where it enters: the method that takes the value raises
  `ValueError` naming it, as `_compute_duration` refuses a speed of 0
  or less ("Speed must be positive"). A tuning value with an
  override range keeps its `lowest` above 0 instead (ADR-0116). Where 0 is a
  valid input, handle it before the division and say what it means. Found in
  the fake drone's high-level move, which divided by its duration unchecked
  (Joe, 2026-12-15).
- **Loose plain values as a class's state.** A status, a flag and a start
  time kept in fields of their own, each changed on its own line, can
  disagree, and nothing says which combinations make sense. Keep values that
  must agree in one frozen dataclass, in one field, and replace the whole
  object when something changes, as the tick step does with `_state`. Values
  that can't disagree get a field each, as its `_log_streaks` does.
  The exception, for now, is a reference to an object that lives as long as
  the class does, passed in and never reassigned: `self._drone`,
  `self._behavior`, `self._recorder`, a tuning group.
  This is for new classes and for state a
  change adds or rewrites; older classes move when their code is next
  rewritten. Found in the tick step's `_behavior_status`,
  `_has_behavior_ticked` and `_flight_ended_at` (Joe, 2026-12-20,
  [ADR-0127](decisions/0127-a-class-keeps-its-changing-state-in-one-frozen-object-the-tick-step-included.md)).
- **Two assignments on one line through a tuple.** `events, self._events =
  tuple(self._events), []` does two separate things in one statement, and
  the reader has to pair each name with its value by position. Write one
  assignment per line: `events = tuple(self._events)`, then
  `self._events = []`. Unpacking a tuple a function returns
  (`low, high = bounds()`) and a swap (`a, b = b, a`) stay on one line,
  since there the parts belong together. The C++ Core Guidelines give the
  same advice for declarations (ES.10, one declaration per statement).
  Found in `drain_events()`, a drone interface method since removed (Joe,
  2026-12-18).
- **Rules mixed into the code that uses them.** A function that holds its
  rules as a chain of `if`s, and also acts on the answer, changes with
  every new rule, and no rule can be read or tested on its own. Prefer a
  rule list (see the glossary): each rule is a small function that takes
  the same input and returns why the rule is broken, or None, and the code
  that uses the list only loops over it. Keep `if` or `match` where a list
  wouldn't pull the two apart: the order of the checks matters, a check
  needs the answer of the one before, what a check means depends on the
  state (a behavior's `decide`), or there are only one or two checks. Found
  in the safety pre-check and `judge`
  ([ADR-0124](decisions/0124-the-safety-layers-rules-become-rule-lists-and-one-shared-check-finds-a-missing-stale-or-non-finite-value.md),
  Joe, 2026-12-19).
