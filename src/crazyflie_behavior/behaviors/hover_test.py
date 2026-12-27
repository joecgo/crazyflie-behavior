"""The hover test (ADR-0030): the behavior for the Hover field test.

Arm, take off (to its tuning's `take_off_height`, ADR-0071), hover, land, then succeed. Each step
waits until the snapshot shows it happened, because commands take effect after
they're sent (latency), and the waits for arming and taking off have time limits.

With chirps (ADR-0053), to see how the buzzer drains the battery: chirp on the
floor and wait `floor_chirp_wait` before arming; chirp every `chirp_period`
from the take-off request until the drone status says not flying; chirp
`landed_chirp_delay` after that, wait `charge_melody_wait`, play "Charge" one note
per tick as each is due, then silence; done `silence_hold` later, so the
silence reaches the drone before the link closes.

Failure rule (ADR-0033): the first refused request ends the test, since it
tests the basic sequence and an unexpected state is the finding. So do its
time limits: arming too slowly ends it at once, and a take-off that doesn't
reach the height asks to land, then goes on from the landing as after a hover.
After any other failure, the safety layer's flight end lands the drone. Every
failure is logged as an error with its reason, and the test ends failed once
it's done. A test the flight end interrupted failed too, at any step: the safety
layer or a stop request cut it short (ADR-0062, ADR-0122).
"""

import logging
from bisect import bisect_right
from collections.abc import Callable
from dataclasses import dataclass, replace
from itertools import accumulate
from typing import ClassVar, NamedTuple

from crazyflie_behavior.behaviors.behavior import Behavior, BehaviorStatus
from crazyflie_behavior.safety.requests import (
    Arm,
    Chirp,
    CommandRequest,
    Land,
    Refused,
    Silence,
    TakeOff,
    Tone,
    Verdict,
    format_broken_rules,
)
from crazyflie_behavior.snapshot import Snapshot
from crazyflie_behavior.tuning import TuningGroup, make_overridable_field

logger = logging.getLogger(__name__)

HOVER_START_TEXT = "Hover test: at "
"""How the log line for the hover's start begins. The log file check finds the hover by it."""
HOVER_END_TEXT = "Hover test: hovered "
"""How the log line for the hover's end begins. A hover cut short never logs it."""


@dataclass(frozen=True, slots=True)
class HoverTestTuning(TuningGroup):
    """The hover test's tuning values (ADR-0115)."""

    NAME: ClassVar[str] = "hover_test"

    take_off_height: float = make_overridable_field(0.5, lowest=0.4, highest=1.0, unit="m")
    """Meters: the height the run takes off to and hovers at. The default is the Hover field test's. Its override
    range is ADR-0071's, which `take_off_time_limit` is sized for."""
    hover_duration: float = make_overridable_field(10.0, lowest=0.0, unit="s")
    """Seconds of hovering at the take-off height. Its override range has no maximum: a long hover ends at the
    low-battery limit (ADR-0116)."""
    height_tolerance: float = 0.1
    """Meters. This close to the take-off height counts as there."""
    arm_time_limit: float = 2.0
    """Seconds for the drone status to show armed."""
    take_off_time_limit: float = 5.0
    """Seconds to reach the take-off height. It leaves room for the worst case to the highest take-off height
    its override range allows: the initial climb's time limit, then the high-level climb."""

    # The chirp schedule (ADR-0053).
    floor_chirp_wait: float = 5.0
    """Seconds from the chirp on the floor to arming."""
    chirp_period: float = 5.0
    """Seconds between chirps in flight, counted from the take-off request."""
    landed_chirp_delay: float = 1.0
    """Seconds from the drone status saying not flying to the chirp after landing."""
    charge_melody_wait: float = 5.0
    """Seconds from the chirp after landing to "Charge"."""
    silence_hold: float = 1.0
    """Seconds from the silence to done: cflib drops writes still waiting when the link closes."""


class Note(NamedTuple):
    """One note of a tune."""

    name: str
    """C, E, G or A."""
    octaves_up: int
    """Octaves above the tune's starting octave."""
    length: float
    """Seconds."""


CHARGE_OCTAVE = 4
"""The octave "Charge" starts in: 4 plays G4 C5 E5 G5 E5 G5."""
CHARGE = (
    Note("G", 0, 0.150),
    Note("C", 1, 0.150),
    Note("E", 1, 0.150),
    Note("G", 1, 0.300),
    Note("E", 1, 0.150),
    Note("G", 1, 0.600),
)
"""The bugle call, played after landing (ADR-0053)."""

CONCERT_PITCH = 440.0
"""Hertz: A4, the tuning reference."""
_SEMITONES_ABOVE_C = {"C": 0, "E": 4, "G": 7, "A": 9}


def compute_note_pitch(name: str, octave: int) -> float:
    """Hertz, in equal temperament."""
    semitones_above_a4 = 12 * (octave - 4) + _SEMITONES_ABOVE_C[name] - _SEMITONES_ABOVE_C["A"]
    return CONCERT_PITCH * 2.0 ** (semitones_above_a4 / 12)


# Built on import, and `Tone` raises for a pitch the buzzer can't play, so such a note fails every run, not just a
# flight with chirps.
_CHARGE_TONES = [Tone(compute_note_pitch(note.name, CHARGE_OCTAVE + note.octaves_up)) for note in CHARGE]
_CHARGE_NOTE_STARTS = list(accumulate((note.length for note in CHARGE[:-1]), initial=0.0))
"""Seconds from the start of "Charge" to each note."""
_CHARGE_LENGTH = sum(note.length for note in CHARGE)
"""Seconds from the start of "Charge" to its silence."""


@dataclass(frozen=True, slots=True)
class _Start:
    """Nothing asked for yet."""


@dataclass(frozen=True, slots=True)
class _FloorChirpWait:
    """Chirped on the floor. Arms when the wait ends."""

    ends_at: float


@dataclass(frozen=True, slots=True)
class _Arming:
    """Waiting for the drone status to show armed."""

    deadline: float


@dataclass(frozen=True, slots=True)
class _TakingOff:
    """Climbing to the take-off height."""

    deadline: float
    next_chirp_at: float | None
    """None without chirps."""


@dataclass(frozen=True, slots=True)
class _Hovering:
    """At the take-off height. Lands when the hover ends."""

    ends_at: float
    next_chirp_at: float | None
    """None without chirps."""


@dataclass(frozen=True, slots=True)
class _Landing:
    """Waiting for the drone status to say not flying."""

    next_chirp_at: float | None
    """None without chirps."""
    has_failed: bool
    """Whether the take-off ran out of time. The test then lands like any other, but ends failed."""


@dataclass(frozen=True, slots=True)
class _LandedChirpDelay:
    """Landed. Chirps when the delay ends."""

    ends_at: float
    has_failed: bool


@dataclass(frozen=True, slots=True)
class _ChargeMelodyWait:
    """Chirped after landing. Starts "Charge" when the wait ends."""

    ends_at: float
    has_failed: bool


@dataclass(frozen=True, slots=True)
class _PlayingCharge:
    """Playing "Charge", then the silence."""

    started_at: float
    last_note_index: int | None
    """The index of the latest note approved, None before the first."""
    has_failed: bool


@dataclass(frozen=True, slots=True)
class _SilenceHold:
    """Silenced. Done when the hold ends."""

    ends_at: float
    has_failed: bool


@dataclass(frozen=True, slots=True)
class _Done:
    """Asks for nothing more."""

    has_failed: bool
    """By the hover test's own rules: a refused request or a time limit."""


_InFlightState = _TakingOff | _Hovering | _Landing
"""The states that chirp every `chirp_period`: from the take-off request until the drone status says not flying.
Without the `type` keyword, so `isinstance` takes it."""

type _HoverTestState = (
    _Start
    | _FloorChirpWait
    | _Arming
    | _InFlightState
    | _LandedChirpDelay
    | _ChargeMelodyWait
    | _PlayingCharge
    | _SilenceHold
    | _Done
)
"""The hover test's behavior state (ADR-0122). Every time in it is a snapshot time. A transition replaces the whole
object, so what a later state needs is handed on."""


class HoverTest(Behavior):
    """Arm, take off, hover, land, then succeed. Optionally with chirps."""

    def __init__(self, tuning: HoverTestTuning, *, should_chirp: bool = False) -> None:
        """`tuning`: the run's, its take-off height and hover duration among them. `should_chirp`: chirp on the floor,
        in flight and after landing, then play "Charge" (ADR-0053)."""
        self._tuning = tuning
        self._should_chirp = should_chirp
        self._state: _HoverTestState = _Start()

    def tick(self, snapshot: Snapshot, ask_safety_layer: Callable[[CommandRequest], Verdict]) -> BehaviorStatus:
        status = snapshot.drone_status
        position = snapshot.position_estimate
        if status is None or position is None:
            raise RuntimeError("tick ran without a drone status or position: the safety pre-check should rule this out")
        now = snapshot.time
        height = position.value.z
        tuning = self._tuning
        match self._state:
            case _Start():
                if self._should_chirp:
                    self._start_floor_chirp_wait(snapshot, ask_safety_layer)
                else:
                    self._start_arming(snapshot, ask_safety_layer)
            case _FloorChirpWait() as wait:
                if now >= wait.ends_at:
                    self._start_arming(snapshot, ask_safety_layer)
            case _Arming() as arming:
                if status.value.is_armed:
                    self._start_taking_off(snapshot, ask_safety_layer)
                elif now > arming.deadline:
                    self._fail(f"the drone didn't report armed within {tuning.arm_time_limit:g} s")
            case _TakingOff() as taking_off:
                if abs(height - tuning.take_off_height) <= tuning.height_tolerance:
                    logger.info("%s%.2f m. Hovering for %g s", HOVER_START_TEXT, height, tuning.hover_duration)
                    self._state = _Hovering(ends_at=now + tuning.hover_duration, next_chirp_at=taking_off.next_chirp_at)
                elif now > taking_off.deadline:
                    self._log_failure(
                        f"not at {tuning.take_off_height:.2f} m after {tuning.take_off_time_limit:g} s "
                        f"(at {height:.2f} m). Landing."
                    )
                    self._start_landing(ask_safety_layer, taking_off, has_failed=True)
            case _Hovering() as hovering:
                if now >= hovering.ends_at:
                    logger.info("%s%g s. Landing.", HOVER_END_TEXT, tuning.hover_duration)
                    self._start_landing(ask_safety_layer, hovering, has_failed=False)
            case _Landing() as landing:
                if not status.value.is_flying:
                    if self._should_chirp:
                        logger.info("Hover test: landed. Chirping in %g s", tuning.landed_chirp_delay)
                        self._state = _LandedChirpDelay(
                            ends_at=now + tuning.landed_chirp_delay, has_failed=landing.has_failed
                        )
                    else:
                        logger.info("Hover test: landed. Done.")
                        self._state = _Done(has_failed=landing.has_failed)
            case _LandedChirpDelay() as delay:
                if now >= delay.ends_at:
                    self._start_charge_melody_wait(snapshot, ask_safety_layer, delay)
            case _ChargeMelodyWait() as wait:
                if now >= wait.ends_at:
                    logger.info('Hover test: playing "Charge"')
                    playing = _PlayingCharge(started_at=now, last_note_index=None, has_failed=wait.has_failed)
                    self._state = playing
                    self._play_charge(snapshot, ask_safety_layer, playing)
            case _PlayingCharge() as playing:
                self._play_charge(snapshot, ask_safety_layer, playing)
            case _SilenceHold() as hold:
                if now >= hold.ends_at:
                    logger.info("Hover test: done.")
                    self._state = _Done(has_failed=hold.has_failed)
            case _Done():
                pass
        # After the match, so a chirp due on the tick that changes the state goes out on that tick.
        if isinstance(self._state, _InFlightState):
            self._chirp_if_due(snapshot, ask_safety_layer, self._state)
        if not isinstance(self._state, _Done):
            return BehaviorStatus.RUNNING
        return BehaviorStatus.FAILED if self._state.has_failed else BehaviorStatus.SUCCEEDED

    def _start_floor_chirp_wait(
        self, snapshot: Snapshot, ask_safety_layer: Callable[[CommandRequest], Verdict]
    ) -> None:
        if self._ask_or_fail(ask_safety_layer, Chirp()):
            logger.info("Hover test: chirp on the floor. Arming in %g s", self._tuning.floor_chirp_wait)
            self._state = _FloorChirpWait(ends_at=snapshot.time + self._tuning.floor_chirp_wait)

    def _start_arming(self, snapshot: Snapshot, ask_safety_layer: Callable[[CommandRequest], Verdict]) -> None:
        if self._ask_or_fail(ask_safety_layer, Arm()):
            logger.info("Hover test: arming")
            self._state = _Arming(deadline=snapshot.time + self._tuning.arm_time_limit)

    def _start_taking_off(self, snapshot: Snapshot, ask_safety_layer: Callable[[CommandRequest], Verdict]) -> None:
        if self._ask_or_fail(ask_safety_layer, TakeOff(self._tuning.take_off_height)):
            logger.info("Hover test: armed. Taking off to %.2f m", self._tuning.take_off_height)
            self._state = _TakingOff(
                deadline=snapshot.time + self._tuning.take_off_time_limit,
                next_chirp_at=snapshot.time + self._tuning.chirp_period if self._should_chirp else None,
            )

    def _start_landing(
        self,
        ask_safety_layer: Callable[[CommandRequest], Verdict],
        flying: _TakingOff | _Hovering,
        *,
        has_failed: bool,
    ) -> None:
        if self._ask_or_fail(ask_safety_layer, Land()):
            self._state = _Landing(next_chirp_at=flying.next_chirp_at, has_failed=has_failed)

    def _start_charge_melody_wait(
        self, snapshot: Snapshot, ask_safety_layer: Callable[[CommandRequest], Verdict], delay: _LandedChirpDelay
    ) -> None:
        if self._ask_or_fail(ask_safety_layer, Chirp()):
            logger.info('Hover test: chirp after landing. "Charge" in %g s', self._tuning.charge_melody_wait)
            self._state = _ChargeMelodyWait(
                ends_at=snapshot.time + self._tuning.charge_melody_wait, has_failed=delay.has_failed
            )

    def _chirp_if_due(
        self, snapshot: Snapshot, ask_safety_layer: Callable[[CommandRequest], Verdict], in_flight: _InFlightState
    ) -> None:
        due_at = in_flight.next_chirp_at
        if due_at is None or snapshot.time < due_at:
            return
        if self._ask_or_fail(ask_safety_layer, Chirp()):
            # The next chirp is due one chirp period after the last one was, unless a long gap between ticks has
            # already passed that time.
            next_chirp_at = due_at + self._tuning.chirp_period
            if next_chirp_at <= snapshot.time:
                next_chirp_at = snapshot.time + self._tuning.chirp_period
            self._state = replace(in_flight, next_chirp_at=next_chirp_at)

    def _play_charge(
        self, snapshot: Snapshot, ask_safety_layer: Callable[[CommandRequest], Verdict], playing: _PlayingCharge
    ) -> None:
        """Request the silence once the last note has ended; before that, the note due now, unless it's the latest one
        approved.

        A note whose whole length falls between two ticks is skipped, so the rest stay on time.
        """
        time_in_charge = snapshot.time - playing.started_at
        if time_in_charge >= _CHARGE_LENGTH:
            if self._ask_or_fail(ask_safety_layer, Silence()):
                self._state = _SilenceHold(
                    ends_at=snapshot.time + self._tuning.silence_hold, has_failed=playing.has_failed
                )
            return
        note_due = bisect_right(_CHARGE_NOTE_STARTS, time_in_charge) - 1
        if note_due != playing.last_note_index and self._ask_or_fail(ask_safety_layer, _CHARGE_TONES[note_due]):
            self._state = replace(playing, last_note_index=note_due)

    def _ask_or_fail(
        self, ask_safety_layer: Callable[[CommandRequest], Verdict], command_request: CommandRequest
    ) -> bool:
        """Make a command request; returns whether it was approved. A refused one ends the hover test."""
        verdict = ask_safety_layer(command_request)
        if isinstance(verdict, Refused):
            self._fail(f"{command_request} was refused: {format_broken_rules(verdict.broken_rules)}")
            return False
        return True

    def _fail(self, message: str) -> None:
        self._log_failure(message)
        self._state = _Done(has_failed=True)

    def _log_failure(self, message: str) -> None:
        logger.error("Hover test failed: %s", message)
