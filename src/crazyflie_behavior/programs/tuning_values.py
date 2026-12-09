"""The tuning values every run logs at start-up and keeps in its recording's header (ADR-0115).

Each run has these shared tuning groups, and its program's own groups if it has any. A value's name is its
constant's name in lower case.

TODO: each group is read from module constants until the packages that use them hold them as dataclasses
(ADR-0115's phase 2, backlog #194).
"""

from crazyflie_behavior.drone import interface
from crazyflie_behavior.drone.crazyflie import adapter, bad_flow_zone, link, log_blocks, take_off_and_landing, touchdown
from crazyflie_behavior.loop import tick_loop, tick_step
from crazyflie_behavior.recording.encoding import TuningGroup
from crazyflie_behavior.safety import safety_layer


def shared_tuning_groups() -> tuple[TuningGroup, ...]:
    """The tuning groups every run logs, whichever adapter and program it uses."""
    return (
        TuningGroup(
            "reading_limits",
            (
                ("stale_after", interface.STALE_AFTER),
                ("touchdown_down_range", interface.TOUCHDOWN_DOWN_RANGE),
                ("flow_velocity_uncertainty", interface.FLOW_VELOCITY_UNCERTAINTY),
                ("floor_max_speed", interface.FLOOR_MAX_SPEED),
            ),
        ),
        TuningGroup(
            "safety",
            (
                ("battery_stale_after", safety_layer.BATTERY_STALE_AFTER),
                ("low_battery_voltage", safety_layer.LOW_BATTERY_VOLTAGE),
                ("battery_sag_voltage", safety_layer.BATTERY_SAG_VOLTAGE),
                ("take_off_max_distance_from_reset_point", safety_layer.TAKE_OFF_MAX_DISTANCE_FROM_RESET_POINT),
                ("velocity_uncertainty_limit_per_meter", safety_layer.VELOCITY_UNCERTAINTY_LIMIT_PER_METER),
                ("max_velocity_uncertainty_limit", safety_layer.MAX_VELOCITY_UNCERTAINTY_LIMIT),
            ),
        ),
        TuningGroup(
            "take_off_and_landing",
            (
                ("initial_climb_speed", bad_flow_zone.INITIAL_CLIMB_SPEED),
                ("final_descent_speed", bad_flow_zone.FINAL_DESCENT_SPEED),
                ("final_descent_height", bad_flow_zone.FINAL_DESCENT_HEIGHT),
                ("initial_climb_time_limit", bad_flow_zone.INITIAL_CLIMB_TIME_LIMIT),
                ("landing_approach_aim_below", take_off_and_landing.LANDING_APPROACH_AIM_BELOW),
                ("landing_approach_backup_time", take_off_and_landing.LANDING_APPROACH_BACKUP_TIME),
                ("landing_approach_speed", take_off_and_landing.LANDING_APPROACH_SPEED),
                ("take_off_height_speed", take_off_and_landing.TAKE_OFF_HEIGHT_SPEED),
                ("hover_settle_duration", take_off_and_landing.HOVER_SETTLE_DURATION),
                ("min_move_duration", take_off_and_landing.MIN_MOVE_DURATION),
                ("take_off_status_grace", take_off_and_landing.TAKE_OFF_STATUS_GRACE),
                ("touchdown_hold", touchdown.TOUCHDOWN_HOLD),
                ("recent_down_range_window", touchdown.RECENT_DOWN_RANGE_WINDOW),
                ("final_descent_time_margin", touchdown.FINAL_DESCENT_TIME_MARGIN),
                ("height_if_unknown", touchdown.HEIGHT_IF_UNKNOWN),
                ("last_resort_landing_speed", adapter.LAST_RESORT_LANDING_SPEED),
                ("low_light_image_quality", adapter.LOW_LIGHT_IMAGE_QUALITY),
            ),
        ),
        TuningGroup(
            "link",
            (
                ("open_link_time_limit", link.OPEN_LINK_TIME_LIMIT),
                ("parameters_time_limit", link.PARAMETERS_TIME_LIMIT),
                ("close_link_time_limit", link.CLOSE_LINK_TIME_LIMIT),
                ("telemetry_wait_time_limit", adapter.TELEMETRY_WAIT_TIME_LIMIT),
                ("not_flying_time_limit", adapter.NOT_FLYING_TIME_LIMIT),
                ("wait_after_silence", adapter.WAIT_AFTER_SILENCE),
            ),
        ),
        TuningGroup(
            "log_periods",
            (
                ("state_period_ms", log_blocks.STATE_PERIOD_MS),
                ("down_range_period_ms", log_blocks.DOWN_RANGE_PERIOD_MS),
                ("multiranger_period_ms", log_blocks.MULTIRANGER_PERIOD_MS),
                ("battery_period_ms", log_blocks.BATTERY_PERIOD_MS),
                ("diagnostic_period_ms", log_blocks.DIAGNOSTIC_PERIOD_MS),
                ("controller_period_ms", log_blocks.CONTROLLER_PERIOD_MS),
                ("take_off_block_period_ms", log_blocks.TAKE_OFF_BLOCK_PERIOD_MS),
                ("take_off_block_duration", log_blocks.TAKE_OFF_BLOCK_DURATION),
            ),
        ),
        TuningGroup("drone_profile", (("thrust_base", link.THRUST_BASE),)),
        TuningGroup(
            "tick",
            (
                ("flight_end_time_limit", tick_step.FLIGHT_END_TIME_LIMIT),
                ("hang_timeout", tick_loop.HANG_TIMEOUT),
            ),
        ),
    )
