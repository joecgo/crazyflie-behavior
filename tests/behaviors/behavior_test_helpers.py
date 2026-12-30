"""Ticks a behavior with hand-built snapshots, for the behaviors' tests."""

from dataclasses import replace

from tests.default_tuning import DECISION_TUNING, READING_LIMITS, SAFETY_TUNING, TAKE_OFF_AND_LANDING_TUNING

from crazyflie_behavior.behaviors.behavior import Behavior, BehaviorStatus, Decision, LogLevel, LogMessage
from crazyflie_behavior.flight_state import FlightState, add_snapshot, count_after_send, count_before_send
from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.safety.approved_commands import make_approved_command
from crazyflie_behavior.safety.requests import BrokenRule, CommandRequest, Refusal
from crazyflie_behavior.safety.tick_context import TickContext
from crazyflie_behavior.snapshot import DroneStatus, RangeReading, RangeReadings, Snapshot, Stamped

ON_THE_FLOOR = DroneStatus(
    is_armed=False, is_flying=False, is_crashed=False, is_tumbled=False, can_arm=True, is_locked=False
)
ARMED = replace(ON_THE_FLOOR, is_armed=True)
FLYING = replace(ARMED, is_flying=True)


def snapshot(time: float, status: DroneStatus, height: float = 0.0) -> Snapshot:
    """A fresh snapshot at `time`, with the drone at `height`."""

    def fresh[T](value: T) -> Stamped[T]:
        return Stamped(value, arrival_time=time, drone_time=None)

    return Snapshot(
        time=time,
        dt=0.05,
        position_estimate=fresh(Vector3(0.0, 0.0, height)),
        velocity_estimate=fresh(Vector3.ZERO),
        velocity_uncertainty=fresh(0.01),
        range_readings=RangeReadings(None, None, None, None, None, fresh(RangeReading.at_distance(height))),
        battery_voltage=fresh(4.0),
        drone_status=fresh(status),
    )


class BehaviorRunner[StateT]:
    """Ticks a behavior and keeps its state, with a stand-in for the safety rules: it approves every command request, or
    refuses every one once `refuse_with` is set.

    The flight state follows every snapshot and approved request, as the tick step's does, so a climb and a landing go
    through their phases. Each decision is made twice, and must come out the same: a behavior is pure (ADR-0128).
    """

    def __init__(
        self,
        behavior: Behavior[StateT],
        refuse_with: BrokenRule | None = None,
        flight_state: FlightState = FlightState(),  # noqa: B008  # frozen, so sharing it is safe
    ) -> None:
        self.refuse_with = refuse_with
        self.requests: list[CommandRequest] = []
        """Every command request so far, refused ones too."""
        self.log_messages: list[LogMessage] = []
        self._behavior = behavior
        self._state = behavior.start_state
        self._flight_state = flight_state

    @property
    def errors(self) -> list[str]:
        return [message.text for message in self.log_messages if message.level is LogLevel.ERROR]

    def tick(self, snapshot: Snapshot) -> BehaviorStatus:
        tuning = TAKE_OFF_AND_LANDING_TUNING
        flight_state = add_snapshot(
            self._flight_state, snapshot, READING_LIMITS, tuning, SAFETY_TUNING.low_battery_voltage
        )
        tick = TickContext(snapshot, flight_state, DECISION_TUNING)
        decision = self._decide(tick, ())
        if self.refuse_with is not None and (requests := get_requests(decision)):
            decision = self._decide(tick, tuple(Refusal(request, (self.refuse_with,)) for request in requests))
            assert get_requests(decision) == [], "asked again after a refusal"
        for request in get_requests(decision):
            approved = make_approved_command(request, tick)
            flight_state = count_before_send(flight_state, approved.command, snapshot.time, tuning)
            flight_state = count_after_send(flight_state, approved.command, approved.phase, snapshot.time)
        self._flight_state = flight_state
        self._state = decision.next_state
        self.log_messages += decision.log_messages
        return decision.status

    def _decide(self, tick: TickContext, refusals: tuple[Refusal, ...]) -> Decision[StateT]:
        decision = self._behavior.decide(self._state, tick, refusals)
        assert self._behavior.decide(self._state, tick, refusals) == decision, "the behavior isn't pure"
        self.requests += get_requests(decision)
        return decision


def get_requests[StateT](decision: Decision[StateT]) -> list[CommandRequest]:
    requests = (decision.movement, decision.buzzer, decision.estimate_reset)
    return [request for request in requests if request is not None]
