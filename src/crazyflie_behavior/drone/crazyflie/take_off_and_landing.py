"""Take-off and landing for the Crazyflie adapter: the initial climb, the landing approach, the final descent and
"may be flying" (ADR-0012, ADR-0019, ADR-0048, ADR-0049).

It sends its commands through `FlightCommands`, so it never imports cflib. The adapter passes in its
`CrazyflieCommands`, which has every method `FlightCommands` lists (ADR-0093). It reads no clock and no telemetry
buffer, and never blocks: it decides from the snapshots `update()` hands it (ADR-0104).
"""

import logging
import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from crazyflie_behavior.drone.crazyflie.adapter_tuning import TakeOffAndLandingTuning
from crazyflie_behavior.drone.crazyflie.bad_flow_zone import has_fresh_flow
from crazyflie_behavior.drone.crazyflie.conversions import compute_move_duration
from crazyflie_behavior.drone.crazyflie.touchdown import (
    TouchdownDetector,
    compute_final_descent_deadline,
    get_fresh_down_distance,
)
from crazyflie_behavior.drone.first_snapshot import NO_SNAPSHOT_MESSAGE
from crazyflie_behavior.drone.interface import ReadingLimits
from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.log_helpers import Streak
from crazyflie_behavior.snapshot import Snapshot
from crazyflie_behavior.take_off_and_landing_events import TakeOffAndLandingEvent, TakeOffAndLandingEventKind

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class _InitialClimb:
    """Level through the bad-flow zone at the start of a take-off (ADR-0048)."""

    take_off_height: float
    """Meters: the take-off's target, climbed to once the initial climb ends."""


@dataclass(frozen=True, slots=True)
class _LandingApproach:
    """A high-level move down, aimed just below the final descent height (ADR-0068)."""

    ends_at: float
    """When the landing approach's backup time ends it, if the down range hasn't ended it first (ADR-0068)."""


@dataclass(frozen=True, slots=True)
class _FinalDescent:
    """Down through the bad-flow zone until touchdown (ADR-0019, ADR-0048, ADR-0099)."""

    deadline: float
    """When the final descent must be over."""
    is_level: bool
    """Level on the down range, or one high-level move down without a fresh down range distance."""


type _Phase = _InitialClimb | _LandingApproach | _FinalDescent | None
"""The take-off and landing phase (ADR-0117). None: no initial climb or landing under way. A transition replaces the
whole object."""


class FlightCommands(Protocol):
    """The sends take-off and landing makes. The adapter's `CrazyflieCommands` has them all (ADR-0093)."""

    def send_level_setpoint(self, vertical_speed: float) -> None: ...

    def go_to(self, position: Vector3, duration: float) -> None: ...

    def go_to_relative(self, offset: Vector3, duration: float, *, linear: bool = False) -> None: ...

    def stop_motors(self) -> None: ...

    def emergency_stop(self) -> None: ...


class TakeOffAndLanding:
    """Take-off and landing, moved on by one tick at each `update` (ADR-0055).

    Keeps the snapshot each `update` hands it, and every command decides from that one (ADR-0104).
    """

    def __init__(
        self, commands: FlightCommands, *, reading_limits: ReadingLimits, tuning: TakeOffAndLandingTuning
    ) -> None:
        self._commands = commands
        self._reading_limits = reading_limits
        self._tuning = tuning
        self._snapshot: Snapshot | None = None
        """The snapshot the latest `update()` handed over (ADR-0104). It's frozen, so keeping it copies nothing."""
        self._is_airborne = False
        self._has_stopped_motors = False
        self._take_off_sent_at = 0.0
        """When the latest take-off was sent, by the time of the snapshot it decided from (ADR-0104). Meaningful while
        airborne."""
        self._phase: _Phase = None
        self._ignored_command_streak = Streak()
        """Commands ignored while crossing the bad-flow zone: the log line comes once per streak (ADR-0111)."""
        self._touchdown_detector = TouchdownDetector(reading_limits, tuning)
        """Kept outside the phases, since one detector can span two: the initial climb's readings set the time limit
        of a final descent that starts during it (ADR-0049, ADR-0117)."""
        self._events: list[TakeOffAndLandingEvent] = []
        """The take-off and landing events since the last `drain_events()` (ADR-0121)."""

    # --- What the adapter reads ---------------------------------------------

    @property
    def is_airborne(self) -> bool:
        """A take-off was sent (or the flight was taken over) and the motors haven't been stopped since. So it's
        true from the moment a take-off is sent, while the drone is still on the floor."""
        return self._is_airborne

    @property
    def has_stopped_motors(self) -> bool:
        """A motor stop was sent on this link, so closing the link waits for not flying (ADR-0058)."""
        return self._has_stopped_motors

    @property
    def is_in_initial_climb(self) -> bool:
        """In the initial climb: level through the bad-flow zone, at the start of a take-off (ADR-0048)."""
        return isinstance(self._phase, _InitialClimb)

    @property
    def is_landing(self) -> bool:
        """A landing is under way: the landing approach or the final descent."""
        return isinstance(self._phase, _LandingApproach | _FinalDescent)

    @property
    def landing_approach_ends_at(self) -> float | None:
        """When the landing approach's backup time ends it, or None outside a landing approach (ADR-0068). Only
        tests read it (ADR-0117)."""
        match self._phase:
            case _LandingApproach(ends_at=ends_at):
                return ends_at
            case _:
                return None

    @property
    def snapshot(self) -> Snapshot | None:
        """The snapshot the latest `update()` handed over, or None before the first (ADR-0104)."""
        return self._snapshot

    def drain_events(self) -> tuple[TakeOffAndLandingEvent, ...]:
        """The take-off and landing events since the last call, oldest first, and empties that list (ADR-0121). It
        sends nothing and changes no phase."""
        events = tuple(self._events)
        self._events = []
        return events

    def get_snapshot_for_commands(self) -> Snapshot:
        """The snapshot every command decides from: the one the latest `update()` handed over (ADR-0104).

        Raises before the first, so no command is sent before the first tick.
        """
        if self._snapshot is None:
            raise RuntimeError(NO_SNAPSHOT_MESSAGE)
        return self._snapshot

    def may_be_flying(self, snapshot: Snapshot | None) -> bool:
        """Whether the drone may be in the air, so stopping it needs a landing (ADR-0032), judged on `snapshot`'s
        drone status and time and on our own flight state (ADR-0104).

        - Not airborne by our own flight state (no take-off or take-over since
          the last motor stop or emergency stop): not flying. The drone status
          can't be trusted here, because after the motors stop it keeps saying
          flying for 2 s.
        - Otherwise, flying if there's no snapshot yet, or its status is
          missing, stale or says flying. When unsure, say flying: a landing
          sent to a drone already down only runs the motors until touchdown is
          confirmed, while stopping the motors of a flying drone drops it.
        - Otherwise (a fresh status says not flying), still flying for
          `take_off_status_grace` after the take-off was sent, because the
          status shows a take-off only after a short delay. A take-off sent
          earlier in the same tick counts too.
        """
        if not self._is_airborne:
            return False
        if snapshot is None:
            return True
        status = snapshot.drone_status
        if status is None or status.is_stale(snapshot.time, self._reading_limits.stale_after) or status.value.is_flying:
            return True
        return snapshot.time - self._take_off_sent_at < self._tuning.take_off_status_grace

    # --- Commands -----------------------------------------------------------

    def take_off(self, height: float, log_take_off_warnings: Callable[[Snapshot], None]) -> bool:
        """Take off to `height`, or move straight to it if the drone may already be flying. Returns whether it was
        sent: not while crossing the bad-flow zone (ADR-0056). `log_take_off_warnings` runs just before an initial
        climb starts, with the snapshot the take-off decides from."""
        snapshot = self.get_snapshot_for_commands()
        if self.log_if_ignored_while_crossing_the_bad_flow_zone("Take-off"):
            return False
        # A landing approach can end on the floor before its final descent: either way the take-off ends it.
        self.cancel_landing()
        if self.may_be_flying(snapshot):
            # Already in the air, above the bad-flow zone: no initial climb.
            self._go_to_height(snapshot, height)
        else:
            log_take_off_warnings(snapshot)
            self._start_initial_climb(height)
        self._is_airborne = True
        self._take_off_sent_at = snapshot.time
        return True

    def land(self) -> None:
        """Start a landing, or only stop the motors of a drone that isn't flying (ADR-0032)."""
        snapshot = self.get_snapshot_for_commands()
        if not self.may_be_flying(snapshot):
            # On the floor, a move down would spin an armed drone's motors up
            # (ADR-0032), so just make sure they're stopped.
            self.stop_motors()
        elif isinstance(self._phase, _InitialClimb):
            # No landing approach during the initial climb (ADR-0049, ADR-0077).
            logger.info("Landing during the initial climb: no landing approach.")
            self._start_final_descent(snapshot)
        elif self._phase is None:
            self._start_landing_approach(snapshot)
        # Otherwise already landing: a new landing approach could climb back up (ADR-0056).

    def _land_after_its_cause_is_recorded(self) -> None:
        """`land()` for an initial climb that ends in a landing, whose event has just said why. On the floor, the motor
        stop adds no event of its own: "motor stop ended the phase" would name the wrong cause (ADR-0121)."""
        if self.may_be_flying(self.get_snapshot_for_commands()):
            self.land()
        else:
            self._stop_motors_after_landing()

    def update(self, snapshot: Snapshot) -> None:
        """Keep `snapshot` for the commands that follow it, then move a take-off or landing under way on by one tick
        (ADR-0055, ADR-0104)."""
        self._snapshot = snapshot
        if self._phase is not None:
            self._touchdown_detector.observe(snapshot)
        match self._phase:
            case _InitialClimb() as climb:
                self._update_initial_climb(snapshot, climb)
            case _LandingApproach() as approach:
                self._update_landing_approach(snapshot, approach)
            case _FinalDescent() as descent:
                self._update_final_descent(snapshot, descent)
            case None:
                pass

    def stop_motors(self) -> None:
        """Stop the motors, and clear `is_airborne` and the phase with them: a stop that left them would leave "may
        be flying" true (ADR-0093)."""
        if self._phase is not None:
            self._add_event(TakeOffAndLandingEvent(TakeOffAndLandingEventKind.MOTOR_STOP_ENDED_PHASE))
        self._stop_motors_after_landing()

    def _stop_motors_after_landing(self) -> None:
        """`stop_motors` without its event, at the end of a landing: the touchdown or time limit event before it
        says why."""
        self._commands.stop_motors()
        self._has_stopped_motors = True
        self._is_airborne = False
        self._phase = None

    def emergency_stop(self) -> None:
        """Cut the motors at once and clear `is_airborne` and the phase, as `stop_motors` does, but leave
        `has_stopped_motors` alone: disconnect waits for not flying only after a motor stop, and the emergency stop
        locks the drone on purpose (ADR-0058). Needs no snapshot (ADR-0013, ADR-0104)."""
        if self._phase is not None:
            self._add_event(TakeOffAndLandingEvent(TakeOffAndLandingEventKind.EMERGENCY_STOP_ENDED_PHASE))
        self._commands.emergency_stop()
        self._is_airborne = False
        self._phase = None

    def take_over_flight(self) -> None:
        """Count the drone as airborne, as after a take-off, but with no take-off grace (ADR-0038)."""
        self._is_airborne = True
        # No take-off of ours, so no status lag to wait out: the drone status can be trusted at once. A land
        # request for a drone that reports it's on the floor then only stops the motors (ADR-0039).
        self._take_off_sent_at = -math.inf

    def cancel_landing(self) -> None:
        """Forget any landing under way; it sends nothing. An initial climb stays."""
        if self.is_landing:
            logger.info("Landing cancelled by a new movement command.")
            self._add_event(TakeOffAndLandingEvent(TakeOffAndLandingEventKind.LANDING_CANCELLED))
            self._phase = None

    def log_if_ignored_while_crossing_the_bad_flow_zone(self, command: str) -> bool:
        """Whether a command is ignored: it is during the initial climb and the final descent (ADR-0056).

        Logs an ignored command once per streak, so it updates the streak.
        """
        match self._phase:
            case _InitialClimb():
                part = "initial climb"
            case _FinalDescent():
                part = "final descent"
            case _:
                self._ignored_command_streak.end()  # not ignored for the bad-flow zone
                return False
        if self._ignored_command_streak.start():
            logger.info("%s ignored during the %s. Logged once per streak.", command, part)
        return True

    # --- Internals ----------------------------------------------------------

    def _add_event(self, event: TakeOffAndLandingEvent) -> None:
        """Keep a take-off and landing event for the next `drain_events()` (ADR-0121)."""
        self._events.append(event)

    def _go_to_height(self, snapshot: Snapshot, height: float) -> None:
        """A high-level move straight up or down to `height`, at the estimated x and y (ADR-0048)."""
        position_estimate = snapshot.position_estimate
        if position_estimate is None:
            # No estimate yet, which connect() rules out (ADR-0031): hold where it is.
            self._commands.go_to_relative(Vector3.ZERO, self._tuning.hover_settle_duration)
            return
        here = position_estimate.value
        duration = compute_move_duration(
            height - here.z, self._tuning.take_off_height_speed, self._tuning.min_move_duration
        )
        self._commands.go_to(Vector3(here.x, here.y, height), duration)

    def _start_initial_climb(self, height: float) -> None:
        """Start climbing level through the bad-flow zone (ADR-0048). The first setpoint goes out at once."""
        self._phase = _InitialClimb(take_off_height=height)
        self._ignored_command_streak.end()  # a new crossing: a new streak
        # A landing during the climb sets its final descent's time limit from these readings (ADR-0049).
        self._touchdown_detector = TouchdownDetector(self._reading_limits, self._tuning)
        logger.info("Initial climb at %g m/s.", self._tuning.initial_climb_speed)
        self._add_event(TakeOffAndLandingEvent(TakeOffAndLandingEventKind.INITIAL_CLIMB_STARTED))
        self._commands.send_level_setpoint(self._tuning.initial_climb_speed)

    def _update_initial_climb(self, snapshot: Snapshot, climb: _InitialClimb) -> None:
        time_limit = self._tuning.initial_climb_time_limit
        if snapshot.time - self._take_off_sent_at >= time_limit:
            logger.warning("The initial climb hasn't ended %g s after the take-off. Landing.", time_limit)
            self._add_event(TakeOffAndLandingEvent(TakeOffAndLandingEventKind.INITIAL_CLIMB_TIME_LIMIT_UP))
            self._land_after_its_cause_is_recorded()
            return
        down_distance = get_fresh_down_distance(snapshot, self._reading_limits)
        if down_distance is None or down_distance.value < self._tuning.final_descent_height:
            self._commands.send_level_setpoint(self._tuning.initial_climb_speed)
        elif has_fresh_flow(snapshot, self._reading_limits):
            self._end_initial_climb(snapshot, down_distance.value, climb.take_off_height)
        else:
            uncertainty = snapshot.velocity_uncertainty
            if uncertainty is not None and uncertainty.is_stale(snapshot.time, self._reading_limits.stale_after):
                # An old reading may be a telemetry stall, not darkness.
                age = uncertainty.compute_age(snapshot.time)
                logger.warning("The velocity uncertainty is %.2f s old at the end of the initial climb. Landing.", age)
                self._add_event(
                    TakeOffAndLandingEvent(
                        TakeOffAndLandingEventKind.INITIAL_CLIMB_STALE_VELOCITY_UNCERTAINTY,
                        velocity_uncertainty_age=age,
                    )
                )
            else:
                logger.warning(
                    "No flow at the end of the initial climb, %.3f m by the down range "
                    "(velocity uncertainty %s). Landing.",
                    down_distance.value,
                    "missing" if uncertainty is None else f"{uncertainty.value:.3f} m/s",
                )
                self._add_event(
                    TakeOffAndLandingEvent(
                        TakeOffAndLandingEventKind.INITIAL_CLIMB_NO_FLOW,
                        down_distance=down_distance.value,
                        velocity_uncertainty=None if uncertainty is None else uncertainty.value,
                    )
                )
            self._land_after_its_cause_is_recorded()

    def _end_initial_climb(self, snapshot: Snapshot, down_distance: float, take_off_height: float) -> None:
        """Hand over to a high-level climb to the take-off height, at the current x and y (ADR-0048, ADR-0077)."""
        self._phase = None
        logger.info(
            "Initial climb done at %.3f m by the down range. Climbing to %.2f m.", down_distance, take_off_height
        )
        self._add_event(
            TakeOffAndLandingEvent(
                TakeOffAndLandingEventKind.INITIAL_CLIMB_HANDED_OVER,
                down_distance=down_distance,
                height=take_off_height,
            )
        )
        self._go_to_height(snapshot, take_off_height)

    def _start_landing_approach(self, snapshot: Snapshot) -> None:
        """A high-level move aimed below the final descent height, or the final descent at once if already there."""
        self._touchdown_detector = TouchdownDetector(self._reading_limits, self._tuning)
        down_distance = get_fresh_down_distance(snapshot, self._reading_limits)
        if down_distance is not None and down_distance.value <= self._tuning.final_descent_height:
            self._start_final_descent(snapshot)
            return
        # A go_to, not the firmware's landing, which switches the motors off when it
        # ends, even above the floor (ADR-0032).
        tuning = self._tuning
        position_estimate = snapshot.position_estimate
        if position_estimate is None:
            # No estimate yet: straight down from the commander's own position, until the
            # down range reaches the final descent height.
            duration = compute_move_duration(
                tuning.height_if_unknown, tuning.landing_approach_speed, tuning.min_move_duration
            )
            self._commands.go_to_relative(Vector3(0.0, 0.0, -tuning.height_if_unknown), duration)
            logger.info(
                "Landing approach with no position estimate: down %.3f m over %.2f s.",
                tuning.height_if_unknown,
                duration,
            )
            self._add_event(
                TakeOffAndLandingEvent(TakeOffAndLandingEventKind.LANDING_APPROACH_STARTED, duration=duration)
            )
        else:
            here = position_estimate.value
            height = min(here.z, tuning.final_descent_height - tuning.landing_approach_aim_below)
            duration = compute_move_duration(here.z - height, tuning.landing_approach_speed, tuning.min_move_duration)
            self._commands.go_to(Vector3(here.x, here.y, height), duration)
            logger.info("Landing approach: down to %.3f m over %.2f s.", height, duration)
            self._add_event(
                TakeOffAndLandingEvent(
                    TakeOffAndLandingEventKind.LANDING_APPROACH_STARTED, height=height, duration=duration
                )
            )
        # The drone trails the `go_to`, so the down range, not the `go_to`'s end, should start
        # the final descent (ADR-0068).
        self._phase = _LandingApproach(ends_at=snapshot.time + duration + tuning.landing_approach_backup_time)

    def _update_landing_approach(self, snapshot: Snapshot, approach: _LandingApproach) -> None:
        # Never a motor stop just because the landing approach's time is up: it may have used a stale height.
        down_distance = get_fresh_down_distance(snapshot, self._reading_limits)
        if down_distance is not None and down_distance.value <= self._tuning.final_descent_height:
            self._start_final_descent(snapshot)
        elif snapshot.time >= approach.ends_at:
            logger.warning(
                "The down range hasn't reached the final descent height %g s after the "
                "landing approach's go_to ended. Starting the final descent.",
                self._tuning.landing_approach_backup_time,
            )
            self._add_event(TakeOffAndLandingEvent(TakeOffAndLandingEventKind.LANDING_APPROACH_BACKUP_TIME_UP))
            self._start_final_descent(snapshot)

    def _update_final_descent(self, snapshot: Snapshot, descent: _FinalDescent) -> None:
        # Stop the motors only once touchdown is confirmed, or at the final descent's time limit.
        if self._touchdown_detector.is_touchdown_confirmed(snapshot):
            logger.info("Touchdown confirmed; stopping the motors.")
            self._add_event(TakeOffAndLandingEvent(TakeOffAndLandingEventKind.TOUCHDOWN_CONFIRMED))
            self._stop_motors_after_landing()
        elif snapshot.time >= descent.deadline:
            logger.warning(
                "Touchdown never confirmed by the down range; the final descent's "
                "time limit is up, so the drone must be on the floor. Stopping the motors."
            )
            self._add_event(TakeOffAndLandingEvent(TakeOffAndLandingEventKind.FINAL_DESCENT_TIME_LIMIT_UP))
            self._stop_motors_after_landing()
        elif descent.is_level:
            self._commands.send_level_setpoint(-self._tuning.final_descent_speed)

    def _start_final_descent(self, snapshot: Snapshot) -> None:
        """Level with a fresh down range distance, else one high-level move down (ADR-0019, ADR-0048, ADR-0099).
        Stops the motors at once if touchdown is already confirmed."""
        if self._touchdown_detector.is_touchdown_confirmed(snapshot):
            logger.info("Touchdown confirmed; stopping the motors.")
            self._add_event(TakeOffAndLandingEvent(TakeOffAndLandingEventKind.TOUCHDOWN_CONFIRMED))
            self._stop_motors_after_landing()
            return
        self._ignored_command_streak.end()  # a new crossing: a new streak
        down_distance = get_fresh_down_distance(snapshot, self._reading_limits)
        heights = [
            self._touchdown_detector.compute_highest_recent_distance(),
            None if down_distance is None else down_distance.value,
        ]
        highest = max((height for height in heights if height is not None), default=None)
        # Both final descents go at one speed (ADR-0099), so they share one time limit.
        deadline = compute_final_descent_deadline(snapshot.time, highest, self._tuning)
        self._phase = _FinalDescent(deadline=deadline, is_level=down_distance is not None)
        if down_distance is not None:
            logger.info("Final descent: level, from %.3f m by the down range.", down_distance.value)
            self._add_event(
                TakeOffAndLandingEvent(
                    TakeOffAndLandingEventKind.FINAL_DESCENT_STARTED_LEVEL, down_distance=down_distance.value
                )
            )
            self._commands.send_level_setpoint(-self._tuning.final_descent_speed)
            return
        logger.warning("Final descent without a fresh down range distance: one high-level move down.")
        # One high-level move straight down until the time limit, past the floor if need be. Unlike streamed
        # setpoints, it keeps going if ticks stop (ADR-0011).
        duration = deadline - snapshot.time
        self._add_event(
            TakeOffAndLandingEvent(TakeOffAndLandingEventKind.FINAL_DESCENT_STARTED_HIGH_LEVEL, duration=duration)
        )
        offset = Vector3(0.0, 0.0, -self._tuning.final_descent_speed * duration)
        self._commands.go_to_relative(offset, duration, linear=True)
