# pyright: basic
# Basic mode because cflib has no type hints (ADR-0004). Everything this module
# exposes is fully typed; the looseness stays inside this file.
"""The drone profile as the Crazyflie adapter writes it to the drone at connect, and what the drone confirmed."""

import logging
import struct

from cflib.crazyflie import Crazyflie

from crazyflie_behavior.drone.crazyflie.adapter_tuning import DroneProfile

logger = logging.getLogger(__name__)

_THRUST_BASE_PARAMETER = "posCtlPid.thrustBase"
_VELOCITY_CAP_PARAMETERS = {
    "posCtlPid.xVelMax": "Velocity cap on x",
    "posCtlPid.yVelMax": "Velocity cap on y",
    "posCtlPid.zVelMax": "Velocity cap on z",
}


def _get_reported_text(value: int | float) -> str:
    """The text cflib reports a written value as. The drone keeps a float in 32 bits, so 0.4 comes back as
    0.4000000059604645."""
    if isinstance(value, float):
        (value,) = struct.unpack("<f", struct.pack("<f", value))
    return str(value)


class WrittenProfile:
    """Writes the drone profile's parameters to the drone, once at connect, and keeps whether the drone confirmed each
    one (ADR-0061, ADR-0126)."""

    def __init__(self, drone_profile: DroneProfile) -> None:
        self._parameters: dict[str, tuple[str, int | float]] = {
            _THRUST_BASE_PARAMETER: ("Thrust base", drone_profile.thrust_base),
            **{name: (label, drone_profile.velocity_cap) for name, label in _VELOCITY_CAP_PARAMETERS.items()},
        }
        """By each parameter's name in the firmware: its name in the log, and the value to write."""
        self._is_confirmed = dict.fromkeys(self._parameters, False)
        """By each parameter's name in the firmware: whether the drone's latest report of it is the value written. Only
        cflib's background thread changes it."""

    @property
    def is_thrust_base_confirmed(self) -> bool:
        return self._is_confirmed[_THRUST_BASE_PARAMETER]

    @property
    def is_velocity_cap_confirmed(self) -> bool:
        """On all three axes."""
        return all(self._is_confirmed[name] for name in _VELOCITY_CAP_PARAMETERS)

    def write(self, crazyflie: Crazyflie, *, take_over_flight: bool) -> None:
        """Write the thrust base and the velocity cap, and log what the drone reports back, unless taking over a
        flight."""
        if take_over_flight:
            # The drone is possibly flying: a new thrust base would change its thrust at once.
            logger.info("Thrust base and velocity cap left as they are: the drone is possibly flying.")
            return
        for complete_name, (label, value) in self._parameters.items():
            group, name = complete_name.split(".")
            crazyflie.param.add_update_callback(group=group, name=name, cb=self._on_profile_parameter_reported)
            try:
                crazyflie.param.set_value(complete_name, value)
            except (KeyError, AttributeError):
                # cflib raises these for a parameter the firmware lacks or can't write, and once the link is
                # lost. The take-off warns and flies on without it.
                cause = "the link is closed" if crazyflie.link is None else "the firmware can't write it"
                logger.warning("%s not sent: %s.", label, cause)

    def _on_profile_parameter_reported(self, name: str, value: str) -> None:
        # cflib calls this on its background thread, inside its parameter writer: an exception here would block
        # every later parameter write. So the value is compared as text, never parsed.
        label, written_value = self._parameters[name]
        is_confirmed = value == _get_reported_text(written_value)
        self._is_confirmed[name] = is_confirmed
        if is_confirmed:
            logger.info("%s confirmed: the drone reports %s.", label, value)
        else:
            logger.warning("%s not confirmed: the drone reports %s, not %s.", label, value, written_value)
