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
tests the basic sequence and an unexpected state is the finding. So does a climb
that fails or a drone that comes down by itself during the take-off, and so do
its time limits: arming too slowly ends it at once, and a take-off that doesn't
reach the height asks to land, then goes on from the landing as after a hover.
After any other failure, the flight end lands the drone. Every
failure is logged as an error with its reason, and the test ends failed once
it's done. A test the flight end interrupted failed too, at any step: the safety
layer or a stop request cut it short (ADR-0062, ADR-0122).
"""

from bisect import bisect_right
from dataclasses import KW_ONLY, dataclass, replace
from itertools import accumulate
from typing import ClassVar, NamedTuple

from crazyflie_behavior.behaviors.behavior import Behavior, BehaviorStatus, Decision, LogMessage
from crazyflie_behavior.behaviors.landing import land
from crazyflie_behavior.behaviors.take_off import start_take_off, take_off
from crazyflie_behavior.drone_commands import Tone
from crazyflie_behavior.flight_state import PhaseEndReason
from crazyflie_behavior.safety.requests import (
    ArmRequest,
    BuzzerRequest,
    ChirpRequest,
    MovementRequest,
    Refusal,
    SilenceRequest,
    TakeOffRequest,
    ToneRequest,
    format_refusals,
)
from crazyflie_behavior.safety.tick_context import TickContext
from crazyflie_behavior.snapshot import Snapshot
from crazyflie_behavior.tuning import TuningGroup, make_overridable_field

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
_CHARGE_TONES = [ToneRequest(Tone(compute_note_pitch(note.name, CHARGE_OCTAVE + note.octaves_up))) for note in CHARGE]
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
    """Landing until the motors are stopped and the drone status says not flying."""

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
    """The index of the latest note played, None before the first."""
    has_failed: bool


@dataclass(frozen=True, slots=True)
class _SilenceHold:
    """Silenced. Done when the hold ends."""

    ends_at: float
    has_failed: bool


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
)
"""The hover test's behavior state (ADR-0122). Every time in it is a snapshot time. A transition replaces the whole
object, so what a later state needs is handed on."""


@dataclass(frozen=True, slots=True)
class HoverTest(Behavior[_HoverTestState]):
    """Arm, take off, hover, land, then succeed. Optionally with chirps."""

    tuning: HoverTestTuning
    """The run's, its take-off height and hover duration among them."""
    _: KW_ONLY
    should_chirp: bool = False
    """Chirp on the floor, in flight and after landing, then play "Charge" (ADR-0053)."""
    start_state: _HoverTestState = _Start()

    def decide(
        self, state: _HoverTestState, tick: TickContext, refusals: tuple[Refusal, ...]
    ) -> Decision[_HoverTestState]:
        if refusals:
            return _finish(state, _make_error(format_refusals(refusals)), has_failed=True)
        decision = self._decide_next_step(state, tick)
        # Last, so a chirp due on the tick that changes the state goes out on that tick.
        return self._add_chirp_if_due(decision, tick.snapshot)

    def _decide_next_step(self, state: _HoverTestState, tick: TickContext) -> Decision[_HoverTestState]:
        """The whole decision, but for the chirps in flight."""
        snapshot = tick.snapshot
        status = snapshot.drone_status
        position = snapshot.position_estimate
        if status is None or position is None:
            raise RuntimeError(
                "decide ran without a drone status or position: the safety pre-check should rule this out"
            )
        now = snapshot.time
        height = position.value.z
        tuning = self.tuning
        match state:
            case _Start() if self.should_chirp:
                message = LogMessage.info(f"Hover test: chirp on the floor. Arming in {tuning.floor_chirp_wait:g} s")
                return _keep_running(_FloorChirpWait(now + tuning.floor_chirp_wait), message, buzzer=ChirpRequest())
            case _FloorChirpWait() if now < state.ends_at:
                return _keep_running(state)
            case _Start() | _FloorChirpWait():
                message = LogMessage.info("Hover test: arming")
                return _keep_running(_Arming(now + tuning.arm_time_limit), message, movement=ArmRequest())
            case _Arming():
                if status.value.is_armed:
                    message = LogMessage.info(f"Hover test: armed. Taking off to {tuning.take_off_height:.2f} m")
                    taking_off = _TakingOff(
                        deadline=now + tuning.take_off_time_limit,
                        next_chirp_at=now + tuning.chirp_period if self.should_chirp else None,
                    )
                    return _keep_running(taking_off, message, movement=start_take_off(tick, tuning.take_off_height))
                if now > state.deadline:
                    message = _make_error(f"the drone didn't report armed within {tuning.arm_time_limit:g} s")
                    return _finish(state, message, has_failed=True)
            case _TakingOff():
                step = take_off(tick, tuning.take_off_height)
                if isinstance(step, PhaseEndReason):
                    return _finish(state, _make_error(step.value), has_failed=True)
                if isinstance(step, TakeOffRequest):  # a second one, which a test never wants
                    message = _make_error("the drone came down by itself during the take-off")
                    return _finish(state, message, has_failed=True)
                if step is None and abs(height - tuning.take_off_height) <= tuning.height_tolerance:
                    message = LogMessage.info(
                        f"{HOVER_START_TEXT}{height:.2f} m. Hovering for {tuning.hover_duration:g} s"
                    )
                    return _keep_running(_Hovering(now + tuning.hover_duration, state.next_chirp_at), message)
                if now > state.deadline:
                    message = _make_error(
                        f"not at {tuning.take_off_height:.2f} m after {tuning.take_off_time_limit:g} s "
                        f"(at {height:.2f} m). Landing."
                    )
                    return _keep_running(_Landing(state.next_chirp_at, has_failed=True), message, movement=land(tick))
                return _keep_running(state, movement=step)
            case _Hovering():
                if now >= state.ends_at:
                    message = LogMessage.info(f"{HOVER_END_TEXT}{tuning.hover_duration:g} s. Landing.")
                    return _keep_running(_Landing(state.next_chirp_at, has_failed=False), message, movement=land(tick))
            case _Landing():
                if tick.flight_state.flight_started_at is not None:  # the motors aren't stopped yet
                    return _keep_running(state, movement=land(tick))
                if not status.value.is_flying:
                    if not self.should_chirp:
                        return _finish(state, LogMessage.info("Hover test: landed. Done."), has_failed=state.has_failed)
                    message = LogMessage.info(f"Hover test: landed. Chirping in {tuning.landed_chirp_delay:g} s")
                    return _keep_running(_LandedChirpDelay(now + tuning.landed_chirp_delay, state.has_failed), message)
            case _LandedChirpDelay():
                if now >= state.ends_at:
                    message = LogMessage.info(
                        f'Hover test: chirp after landing. "Charge" in {tuning.charge_melody_wait:g} s'
                    )
                    return _keep_running(
                        _ChargeMelodyWait(now + tuning.charge_melody_wait, state.has_failed),
                        message,
                        buzzer=ChirpRequest(),
                    )
            case _ChargeMelodyWait():
                if now >= state.ends_at:
                    playing = _PlayingCharge(started_at=now, last_note_index=None, has_failed=state.has_failed)
                    return self._play_charge(playing, snapshot, LogMessage.info('Hover test: playing "Charge"'))
            case _PlayingCharge():
                return self._play_charge(state, snapshot)
            case _SilenceHold():
                if now >= state.ends_at:
                    return _finish(state, LogMessage.info("Hover test: done."), has_failed=state.has_failed)
        return _keep_running(state)

    def _add_chirp_if_due(self, decision: Decision[_HoverTestState], snapshot: Snapshot) -> Decision[_HoverTestState]:
        """The decision, with a chirp too if it leaves the drone in flight with one due."""
        in_flight = decision.next_state
        if not isinstance(in_flight, _InFlightState):
            return decision
        due_at = in_flight.next_chirp_at
        if due_at is None or snapshot.time < due_at:
            return decision
        # The next chirp is due one chirp period after this one was, unless a long gap between ticks has already passed
        # that time.
        next_chirp_at = due_at + self.tuning.chirp_period
        if next_chirp_at <= snapshot.time:
            next_chirp_at = snapshot.time + self.tuning.chirp_period
        return replace(decision, next_state=replace(in_flight, next_chirp_at=next_chirp_at), buzzer=ChirpRequest())

    def _play_charge(
        self, playing: _PlayingCharge, snapshot: Snapshot, *log_messages: LogMessage
    ) -> Decision[_HoverTestState]:
        """Request the silence once the last note has ended; before that, the note due now, unless it's already
        playing.

        A note whose whole length falls between two ticks is skipped, so the rest stay on time.
        """
        time_in_charge = snapshot.time - playing.started_at
        if time_in_charge >= _CHARGE_LENGTH:
            silence_hold = _SilenceHold(ends_at=snapshot.time + self.tuning.silence_hold, has_failed=playing.has_failed)
            return _keep_running(silence_hold, *log_messages, buzzer=SilenceRequest())
        note_due = bisect_right(_CHARGE_NOTE_STARTS, time_in_charge) - 1
        if note_due == playing.last_note_index:
            return _keep_running(playing, *log_messages)
        return _keep_running(replace(playing, last_note_index=note_due), *log_messages, buzzer=_CHARGE_TONES[note_due])


def _keep_running(
    next_state: _HoverTestState,
    *log_messages: LogMessage,
    movement: MovementRequest | None = None,
    buzzer: BuzzerRequest | None = None,
) -> Decision[_HoverTestState]:
    """The decision of a hover test that isn't done."""
    return Decision(BehaviorStatus.RUNNING, next_state, movement, buzzer, log_messages=log_messages)


def _finish(state: _HoverTestState, message: LogMessage, *, has_failed: bool) -> Decision[_HoverTestState]:
    """The hover test's last decision: it asks for nothing more. `has_failed`: by the hover test's own rules, a refused
    request or a time limit."""
    status = BehaviorStatus.FAILED if has_failed else BehaviorStatus.SUCCEEDED
    return Decision(status, state, log_messages=(message,))


def _make_error(message: str) -> LogMessage:
    return LogMessage.error(f"Hover test failed: {message}")
