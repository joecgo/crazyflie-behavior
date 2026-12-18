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
it's done. A test the flight end interrupted failed too, as when the safety
layer or a stop request cut the hover short, unless its own landing was over
with no failure before it (ADR-0062, ADR-0122).
"""

import logging
import math
from bisect import bisect_right
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from itertools import accumulate
from typing import ClassVar, NamedTuple

from crazyflie_behavior.behaviors.behavior import Behavior, BehaviorStatus
from crazyflie_behavior.safety.requests import Arm, Chirp, CommandRequest, Land, Silence, TakeOff, Tone, Verdict
from crazyflie_behavior.snapshot import Snapshot
from crazyflie_behavior.tuning import TuningGroup, make_overridable_field

logger = logging.getLogger(__name__)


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


class _Step(Enum):
    FLOOR_CHIRP = "chirp on the floor"
    AFTER_FLOOR_CHIRP = "after the chirp on the floor"
    START = "start"
    ARMING = "arming"
    TAKING_OFF = "taking off"
    HOVERING = "hovering"
    LANDING = "landing"
    LANDED = "landed"
    AFTER_LANDED_CHIRP = "after the chirp after landing"
    CHARGE = "playing Charge"
    SILENCED = "silenced"
    DONE = "done"


_IN_FLIGHT_STEPS = {_Step.TAKING_OFF, _Step.HOVERING, _Step.LANDING}
"""The steps that chirp every `chirp_period`: from the take-off request until the drone status says not flying."""


class HoverTest(Behavior):
    """Arm, take off, hover, land, then succeed. Optionally with chirps."""

    def __init__(self, tuning: HoverTestTuning, *, should_chirp: bool = False) -> None:
        """`tuning`: the run's, its take-off height and hover duration among them. `should_chirp`: chirp on the floor,
        in flight and after landing, then play "Charge" (ADR-0053)."""
        self._tuning = tuning
        self._hover_duration = tuning.hover_duration
        self._take_off_height = tuning.take_off_height
        self._should_chirp = should_chirp
        self._step = _Step.FLOOR_CHIRP if should_chirp else _Step.START
        self._step_started_at = 0.0
        """The snapshot time the current step started."""
        self._next_chirp_at = math.inf
        """The snapshot time of the next chirp in flight."""
        self._last_charge_note_index: int | None = None
        """The index of the latest note approved."""
        self._has_failed = False
        """By its own rules: a refused request or a time limit."""
        self._has_own_landing_ended_without_failing = False

    @property
    def has_own_landing_ended_without_failing(self) -> bool:
        """Whether its own landing is over, with no failure before it: during the landing, a snapshot's
        `may_be_flying` turned false. The drone status says not flying only later, long enough for a failed safety
        pre-check to end the run while the test still runs; the test is interrupted then, and passed (ADR-0062,
        ADR-0122)."""
        return self._has_own_landing_ended_without_failing

    def tick(self, snapshot: Snapshot, ask_safety_layer: Callable[[CommandRequest], Verdict]) -> BehaviorStatus:
        status = snapshot.drone_status
        position = snapshot.position_estimate
        if status is None or position is None:
            raise RuntimeError("tick ran without a drone status or position: the safety pre-check should rule this out")
        now = snapshot.time
        time_in_step = now - self._step_started_at
        height = position.value.z
        match self._step:
            case _Step.FLOOR_CHIRP:
                if self._ask_or_fail(ask_safety_layer, Chirp(), now):
                    logger.info("Hover test: chirp on the floor. Arming in %g s", self._tuning.floor_chirp_wait)
                    self._start_step(_Step.AFTER_FLOOR_CHIRP, now)
            case _Step.AFTER_FLOOR_CHIRP:
                if time_in_step >= self._tuning.floor_chirp_wait:
                    self._arm(ask_safety_layer, now)
            case _Step.START:
                self._arm(ask_safety_layer, now)
            case _Step.ARMING:
                if status.value.is_armed:
                    if self._ask_or_fail(ask_safety_layer, TakeOff(self._take_off_height), now):
                        logger.info("Hover test: armed. Taking off to %.2f m", self._take_off_height)
                        self._start_step(_Step.TAKING_OFF, now)
                        self._next_chirp_at = now + self._tuning.chirp_period
                elif time_in_step > self._tuning.arm_time_limit:
                    self._fail(f"the drone didn't report armed within {self._tuning.arm_time_limit:g} s", now)
            case _Step.TAKING_OFF:
                if abs(height - self._take_off_height) <= self._tuning.height_tolerance:
                    logger.info("Hover test: at %.2f m. Hovering for %g s", height, self._hover_duration)
                    self._start_step(_Step.HOVERING, now)
                elif time_in_step > self._tuning.take_off_time_limit:
                    self._fail(
                        f"not at {self._take_off_height:.2f} m after {self._tuning.take_off_time_limit:g} s "
                        f"(at {height:.2f} m). Landing.",
                        now,
                    )
                    self._land(ask_safety_layer, now)
            case _Step.HOVERING:
                if time_in_step >= self._hover_duration:
                    logger.info("Hover test: hovered %g s. Landing.", self._hover_duration)
                    self._land(ask_safety_layer, now)
            case _Step.LANDING:
                if not snapshot.may_be_flying and not self._has_failed:
                    self._has_own_landing_ended_without_failing = True
                if not status.value.is_flying:
                    if self._should_chirp:
                        logger.info("Hover test: landed. Chirping in %g s", self._tuning.landed_chirp_delay)
                        self._start_step(_Step.LANDED, now)
                    else:
                        logger.info("Hover test: landed. Done.")
                        self._start_step(_Step.DONE, now)
            case _Step.LANDED:
                if time_in_step >= self._tuning.landed_chirp_delay and self._ask_or_fail(
                    ask_safety_layer, Chirp(), now
                ):
                    logger.info('Hover test: chirp after landing. "Charge" in %g s', self._tuning.charge_melody_wait)
                    self._start_step(_Step.AFTER_LANDED_CHIRP, now)
            case _Step.AFTER_LANDED_CHIRP:
                if time_in_step >= self._tuning.charge_melody_wait:
                    logger.info('Hover test: playing "Charge"')
                    self._start_step(_Step.CHARGE, now)
                    self._play_charge(ask_safety_layer, now, time_in_charge=0.0)
            case _Step.CHARGE:
                self._play_charge(ask_safety_layer, now, time_in_step)
            case _Step.SILENCED:
                if time_in_step >= self._tuning.silence_hold:
                    logger.info("Hover test: done.")
                    self._start_step(_Step.DONE, now)
            case _Step.DONE:
                pass
        if self._should_chirp and self._step in _IN_FLIGHT_STEPS and now >= self._next_chirp_at:
            self._chirp_in_flight(ask_safety_layer, now)
        if self._step is not _Step.DONE:
            return BehaviorStatus.RUNNING
        return BehaviorStatus.FAILED if self._has_failed else BehaviorStatus.SUCCEEDED

    def _arm(self, ask_safety_layer: Callable[[CommandRequest], Verdict], now: float) -> None:
        if self._ask_or_fail(ask_safety_layer, Arm(), now):
            logger.info("Hover test: arming")
            self._start_step(_Step.ARMING, now)

    def _land(self, ask_safety_layer: Callable[[CommandRequest], Verdict], now: float) -> None:
        if self._ask_or_fail(ask_safety_layer, Land(), now):
            self._start_step(_Step.LANDING, now)

    def _chirp_in_flight(self, ask_safety_layer: Callable[[CommandRequest], Verdict], now: float) -> None:
        if self._ask_or_fail(ask_safety_layer, Chirp(), now):
            # The next chirp is due one chirp period after the last one was, unless a long gap between ticks has
            # already passed that time.
            self._next_chirp_at += self._tuning.chirp_period
            if self._next_chirp_at <= now:
                self._next_chirp_at = now + self._tuning.chirp_period

    def _play_charge(
        self, ask_safety_layer: Callable[[CommandRequest], Verdict], now: float, time_in_charge: float
    ) -> None:
        """Request the silence once the last note has ended; before that, the note due now, unless it's the latest one
        approved.

        A note whose whole length falls between two ticks is skipped, so the rest stay on time.
        """
        if time_in_charge >= _CHARGE_LENGTH:
            if self._ask_or_fail(ask_safety_layer, Silence(), now):
                self._start_step(_Step.SILENCED, now)
            return
        note_due = bisect_right(_CHARGE_NOTE_STARTS, time_in_charge) - 1
        if note_due != self._last_charge_note_index and self._ask_or_fail(
            ask_safety_layer, _CHARGE_TONES[note_due], now
        ):
            self._last_charge_note_index = note_due

    def _ask_or_fail(
        self,
        ask_safety_layer: Callable[[CommandRequest], Verdict],
        command_request: CommandRequest,
        now: float,
    ) -> bool:
        """Make a command request; returns whether it was approved. A refused one ends the hover test."""
        verdict = ask_safety_layer(command_request)
        if not verdict.is_approved:
            self._fail(f"{command_request} was refused: {verdict.reason}", now)
        return verdict.is_approved

    def _fail(self, reason: str, now: float) -> None:
        logger.error("Hover test failed: %s", reason)
        self._has_failed = True
        self._start_step(_Step.DONE, now)

    def _start_step(self, step: _Step, now: float) -> None:
        self._step = step
        self._step_started_at = now
