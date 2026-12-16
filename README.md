# crazyflie-behavior

**[Take the project tour](https://joecgo.com/crazyflie-project-tour/):** an interactive walk through the code, starting with the Crazyflie adapter.

[![checks](https://github.com/joecgo/crazyflie-behavior/actions/workflows/checks.yml/badge.svg)](https://github.com/joecgo/crazyflie-behavior/actions/workflows/checks.yml)

Autonomous behavior experiments for the [Bitcraze Crazyflie 2.1+](https://www.bitcraze.io/products/crazyflie-2-1-plus/) nano drone, written in Python with [cflib](https://github.com/bitcraze/crazyflie-lib-python).

**The goal: a drone that plays hide-and-seek with a small child.** While the
child waits behind a gate, the drone flies off, hides behind a wall, lands and
turns its motors off. The child hunts for it, and when they pick it up, it
lights up and the drone plays a fanfare. Game-AI techniques (a map of the
room, choosing hiding spots, line-of-sight checks) on a real robot, where
sensors are noisy and positions drift. The game is safe by design: the drone
flies only when the play area is empty. See [the rules](docs/hide-and-seek.md).
The second game is [Catch the bird](docs/catch-the-bird.md).

The behavior logic is kept separate from the drone connection, so the same
logic runs against a mock drone, a simulator, or real hardware.

## How this project is built

I set the goals, priorities and constraints, and I make every design decision,
recorded as Architecture Decision Records with the options considered (see the
[index](docs/decisions/README.md)). Most options, and all implementation and
verification, are AI-assisted (Claude Code). Each record notes whether a
decision was my own idea, an AI recommendation I accepted, or one I overrode.
The code follows the shared vocabulary in [`docs/glossary.md`](docs/glossary.md).
Real-world testing is documented session by session in
[`docs/field-testing/`](docs/field-testing/README.md).

## Setup (Windows)

Requires Python 3.12 (`py -3.12 --version` to check).

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
```

`.venv` is this project's private copy of Python and its packages (similar to a
per-solution NuGet packages folder). It is git-ignored; `pyproject.toml` lists
the dependencies, with exact versions, so the environment can be rebuilt.
`-e` installs the project in editable mode: code changes take effect without
reinstalling.

**PyCharm:** Settings → Project → Python Interpreter → Add Interpreter →
Existing → `.venv\Scripts\python.exe`.

## Checks

The same four checks run locally and in continuous integration on every push:

```powershell
.venv\Scripts\ruff format --check .   # formatting
.venv\Scripts\ruff check .            # lint
.venv\Scripts\pyright                 # strict type checking
.venv\Scripts\python -m pytest        # tests and architecture fitness functions
```

In PyCharm, the **tests** run configuration runs the test suite.

## Hardware smoke test

```powershell
.venv\Scripts\python tools\first_flight.py
```

Without hardware it reports that no Crazyflie was found, which confirms the
setup works. In PyCharm, use the **first_flight** run configuration.

## Bench program

```powershell
.venv\Scripts\python -m crazyflie_behavior.programs.bench
.venv\Scripts\python -m crazyflie_behavior.programs.bench --crazyflie
```

It connects, runs the tick loop and records every snapshot, but never commands
the drone: the Bench field test, propellers on
([ADR-0044](docs/decisions/0044-the-bench-is-flown-with-propellers-on.md)). Without `--crazyflie` it uses
the mock adapter. The console shows a summary every second, with how old each
value is, which also goes to a log file in `logs/`; every snapshot is in the run's
recording in `recordings/`. (With the mock
adapter every value is 0 ms old: it streams them all again with each
snapshot.) In PyCharm, use the **bench** or **bench (Crazyflie)** run
configuration.

Stop it with Ctrl+C in a terminal, or PyCharm's Stop button. To see what the
Stop button does, check the end of the log: a "Tick loop summary" line means
the program shut down cleanly; without it, Stop ended the program outright.

## Hover program

```powershell
.venv\Scripts\python -m crazyflie_behavior.programs.hover
.venv\Scripts\python -m crazyflie_behavior.programs.hover --crazyflie
.venv\Scripts\python -m crazyflie_behavior.programs.hover --crazyflie --set hover_test.hover_duration=60
```

It runs the hover test once, for the Hover field test: arm, take off to 0.5 m,
hover 10 s, land. `--set` changes a tuning value for one run, within its
override range, such as the hover duration above
([ADR-0116](docs/decisions/0116-a-tuning-value-is-overridden-per-run-with-set-only-within-its-override-range.md)). Without
`--crazyflie` it flies the mock adapter. Every command goes through the
safety layer, whose pre-check lands the drone on stale data, a low battery or
a crash ([ADR-0030](docs/decisions/0030-minimal-safety-layer-for-first-flight.md)).
The console shows each step and each command sent, and the log file gets
every snapshot. In a terminal, Ctrl+C lands the drone. In PyCharm, use the **hover** or
**hover (Crazyflie)** run configuration.

## Failsafe program

```powershell
.venv\Scripts\python -m crazyflie_behavior.programs.failsafe --fault-at climb
.venv\Scripts\python -m crazyflie_behavior.programs.failsafe --crazyflie --fault-at hover
```

It runs the Failsafe low or Failsafe high field test: arm and take off to
0.5 m. A wrapper around the drone forges a low battery voltage ("FAULT
INJECTED" in the log), so the safety layer's real pre-check fails and its real
failsafe lands the drone
([ADR-0041](docs/decisions/0041-failsafe-tests-inject-a-fault-into-the-pre-check.md)).
`--fault-at climb` (Failsafe low) forges it during the initial climb, once the
down range is at least 0.05 m; `--fault-at hover` (Failsafe high) after about
3 s of hovering
([ADR-0049](docs/decisions/0049-failsafe-low-fires-its-fault-during-the-initial-climb.md),
[ADR-0057](docs/decisions/0057-failsafe-low-fires-at-5-cm.md)).
Without `--crazyflie` it uses the mock adapter. The exit code is 0 only if the
failsafe landed the drone; if the fault never takes effect, the program lands the
drone normally after a time limit and the test has failed. In PyCharm, use the
**failsafe low**, **failsafe high** or **failsafe ... (Crazyflie)** run
configurations.

## Rescue landing and emergency stop

If a program is lost with the drone in the air, run the rescue landing, not the
program that was flying: that one refuses to connect to a flying drone
([ADR-0038](docs/decisions/0038-connecting-to-a-flying-drone.md)).

```powershell
.venv\Scripts\python -m crazyflie_behavior.programs.rescue_landing --crazyflie
```

It takes over the flight without resetting the position estimate and lands the
drone with the normal landing. Without `--crazyflie` it lands a mock drone left
hovering. In PyCharm, use the **rescue landing (Crazyflie)** run configuration.

The last resort, for a drone out of reach, stops the motors at once: the drone
drops, so slide something soft under it first.

```powershell
.venv\Scripts\python tools\emergency_stop.py
```

## Hardware

- Crazyflie 2.1+ (about 7 minutes of flight per battery) and Crazyradio 2.0 USB dongle
- Flow deck (needed for stable autonomous hover)
- Multi-ranger deck (obstacle sensing and mapping)
- Buzzer deck (hint chirps)
- Long pins (19+2+4 mm) to stack three decks. Bottom to top: Flow deck,
  Crazyflie, battery, Buzzer deck, Multi-ranger. Check each deck's arrow
  points forward: a Flow deck on backwards isn't detected.
- PS5 controller (DualSense), optional, for the operator controls
  ([ADR-0027](docs/decisions/0027-operator-controls.md)). A USB cable is safer
  than Bluetooth for flights: an unplugged cable is noticed at once.

Setting up on Windows (first done 2026-11-04):

- **Crazyradio 2.0:** a new one may hold only its bootloader (Zadig shows
  "nRF UF2", and a drive appears). Drag the Crazyradio PA emulation `.uf2`
  from the [crazyradio2-firmware releases](https://github.com/bitcraze/crazyradio2-firmware/releases)
  onto that drive.
- **USB driver:** in Zadig (Options > List All Devices), install
  **libusb-win32** on the Crazyradio (USB ID 1915 7777). cflib finds the radio
  through the libusb0 backend on Windows, so WinUSB doesn't work.
- **Drone firmware:** the pinned release
  ([ADR-0047](docs/decisions/0047-pinned-firmware-release-warn-on-mismatch.md)),
  flashed with Bitcraze's `cfclient` from its own virtual environment outside
  this repo (for example `C:\Users\<you>\.venvs\cfclient`), so it can't
  change the project's cflib version.

## Layout

```
src/crazyflie_behavior/
  geometry.py       # Vector3
  snapshot.py       # the per-tick snapshot and the types inside it
  timing/           # clocks: real and simulated
  loop/             # the tick loop (keeps time) and the tick step (what a tick does)
  safety/           # the safety layer: the only code that sends commands to the drone
  behaviors/        # behaviors, such as the hover test: they make command requests
  programs/         # runnable programs (bench, hover, failsafe, rescue landing) and their start-up code
  drone/            # drone interface, telemetry buffer, mock adapter
    crazyflie/      # Crazyflie adapter: the only code that imports cflib
tests/
  architecture/     # fitness functions: ADR rules enforced as tests
tools/
  first_flight.py   # hardware smoke test: scan for a Crazyflie
  emergency_stop.py # last resort: stop a drone's motors over the radio
docs/
  hide-and-seek.md  # the rules of the first game
  catch-the-bird.md # the rules of the second game
  glossary.md       # the project's shared vocabulary
  coding-style.md   # conventions the tools can't check
  decisions/        # Architecture Decision Records (ADRs)
  decision-backlog.md  # open design questions, in order of need
  field-testing/    # real-world test process, test logs and session docs
  cflib-primer.md   # how cflib works, checked against the installed version
  claude-mistakes.md  # mistakes Claude made, and what they say about its weak spots
```
