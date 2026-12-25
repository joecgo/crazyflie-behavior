# pyright: basic
# Basic mode because cflib has no type hints (ADR-0004). Everything this module
# exposes is fully typed; the looseness stays inside this file.
"""The Crazyflie adapter's radio link: opening and closing it, the parameters and decks, the lost link and the drone
profile (ADR-0093).

Owns cflib's `SyncCrazyflie`: the adapter and its other parts look up `crazyflie` on every call and keep no reference
to it.
"""

import logging
import struct
from typing import ClassVar

import cflib.crtp
from cflib.crazyflie import Crazyflie
from cflib.crazyflie.syncCrazyflie import SyncCrazyflie

from crazyflie_behavior.drone.crazyflie.adapter_tuning import DroneProfile, LinkTuning
from crazyflie_behavior.drone.crazyflie.time_limit import run_with_time_limit
from crazyflie_behavior.timing.clock import Clock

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


class CrazyflieLink:
    """The radio link to one Crazyflie: opening and closing it, the parameters and decks, the lost link and the
    drone profile (ADR-0093)."""

    _are_drivers_initialized: ClassVar[bool] = False
    """On the class, not each link: `connect()` builds a new link, and cflib's driver list is one for the program."""

    def __init__(
        self,
        clock: Clock,
        uri: str,
        cache_directory: str,
        *,
        take_over_flight: bool,
        link_tuning: LinkTuning,
        drone_profile: DroneProfile,
    ) -> None:
        """`take_over_flight`: leave the drone profile unwritten, since the drone is possibly flying (ADR-0061)."""
        self._clock = clock
        self._link_tuning = link_tuning
        self._uri = uri
        self._cache_directory = cache_directory
        self._take_over_flight = take_over_flight
        self._sync_crazyflie: SyncCrazyflie | None = None
        self._profile_parameters: dict[str, tuple[str, int | float]] = {
            _THRUST_BASE_PARAMETER: ("Thrust base", drone_profile.thrust_base),
            **{name: (label, drone_profile.velocity_cap) for name, label in _VELOCITY_CAP_PARAMETERS.items()},
        }
        """Each drone profile parameter written at connect: its name in the log and its value (ADR-0061, ADR-0126)."""
        self._is_profile_parameter_confirmed = dict.fromkeys(self._profile_parameters, False)
        """Whether the drone's latest report of each was the value written. Written on cflib's background thread."""
        self._lost_link_message: str | None = None
        """cflib's message for a lost link (ADR-0084). Written on whichever thread cflib reports it from."""
        self._is_lost_link_raised = False
        """A snapshot or a wait has raised for the lost link, so `disconnect()` doesn't raise for it again."""

    @property
    def crazyflie(self) -> Crazyflie:
        """The cflib `Crazyflie` of the link; raises when there's none. Look it up on every use: `open()` makes a new
        one."""
        if self._sync_crazyflie is None:
            raise RuntimeError("Not connected: call connect() first.")
        return self._sync_crazyflie.cf

    @property
    def has_link_to_close(self) -> bool:
        """From the start of `open()` until `close()`, so also while opening and after a lost link."""
        return self._sync_crazyflie is not None

    @property
    def is_thrust_base_confirmed(self) -> bool:
        return self._is_profile_parameter_confirmed[_THRUST_BASE_PARAMETER]

    @property
    def is_velocity_cap_confirmed(self) -> bool:
        """On all three axes."""
        return all(self._is_profile_parameter_confirmed[name] for name in _VELOCITY_CAP_PARAMETERS)

    @property
    def is_lost(self) -> bool:
        """cflib reported the link lost (ADR-0084)."""
        return self._lost_link_message is not None

    @property
    def is_lost_link_raised(self) -> bool:
        return self._is_lost_link_raised

    def open(self) -> None:
        """Open the link and read the parameters, each with its time limit (ADR-0029). Blocks."""
        self._init_drivers_once()
        sync_crazyflie = SyncCrazyflie(self._uri, cf=Crazyflie(rw_cache=self._cache_directory))
        self._sync_crazyflie = sync_crazyflie  # tracked from the start, so cleanup always finds it
        # Before the link opens, so no lost link goes unheard (ADR-0084).
        sync_crazyflie.cf.connection_lost.add_callback(self._on_connection_lost)
        # cflib's blocking steps each get a time limit, waited for in short
        # slices so the interrupt signal gets through, even on Windows (ADR-0029).
        run_with_time_limit(
            "Opening the link",
            sync_crazyflie.open_link,  # raises if it can't connect
            self._link_tuning.open_link_time_limit,
            advice="Check the Crazyflie is switched on, charged and in range.",
            clock=self._clock,
            # Stop a connection still under way, without cflib's zero-thrust
            # setpoint: the drone is possibly flying (ADR-0038). When connecting
            # fails on its own, cflib closes the link itself.
            on_abandon=self.close_radio_link_only,
        )
        run_with_time_limit(
            "Reading the parameters",
            sync_crazyflie.wait_for_params,
            self._link_tuning.parameters_time_limit,
            advice="The link may have dropped: check the Crazyflie is still switched on.",
            clock=self._clock,
        )

    @staticmethod
    def _init_drivers_once() -> None:
        # cflib.crtp.init_drivers() appends to a global driver list on every call,
        # so a second call would register every driver twice. The flag is set on CrazyflieLink itself,
        # so a subclass shares it.
        if not CrazyflieLink._are_drivers_initialized:
            cflib.crtp.init_drivers()
            CrazyflieLink._are_drivers_initialized = True

    def close(self, *, radio_link_only: bool) -> None:
        """Close the link if there is one, only its radio link when `radio_link_only` (ADR-0038). Blocks.

        A full close has a time limit (cflib's own has none): past it, the close is abandoned with a warning. A close
        counts as done however it ends, so no link is closed twice (ADR-0114)."""
        if self._sync_crazyflie is None:
            return
        try:
            if radio_link_only:
                # The drone is possibly flying: cflib's close_link() would drop it (ADR-0038).
                self.close_radio_link_only()
            else:
                try:
                    run_with_time_limit(
                        "Closing the link",
                        # A link lost during the close can leave its wait with no end.
                        self._sync_crazyflie.close_link,
                        self._link_tuning.close_link_time_limit,
                        advice="Abandoned: the drone is on the floor, and the Crazyradio is freed when the program "
                        "exits.",
                        clock=self._clock,
                        # No on_abandon calling close_radio_link_only(): that close has no time limit, and could hang
                        # in the same wait as the stuck close.
                    )
                except TimeoutError as error:
                    # Only the time limit's error is caught: the close's own error, or a sim clock failing the test,
                    # still propagates.
                    logger.warning("%s", error)
        finally:
            # Also after the interrupt signal or the close's own error, so disconnect() doesn't close it again.
            self._sync_crazyflie = None

    def close_radio_link_only(self) -> None:
        """Turn off the radio link and nothing else, so a flying drone keeps flying (ADR-0038).

        cflib's `Crazyflie.close_link()` first sends a zero-thrust setpoint, which
        would drop a flying drone. This does three of its other steps, in the same
        order: close the link, stop the incoming packet handler, and call the
        disconnected callbacks. It skips the rest (re-creating the incoming packet
        handler, clearing the expected answers, setting the state to disconnected),
        which matters only to a Crazyflie object that is used again: `connect()`
        always makes a new one. It uses cflib internals (`link`, `incoming`):
        re-check it against `close_link()` whenever cflib is upgraded. Safe to call
        twice, and when the link isn't open.
        """
        if self._sync_crazyflie is None:
            return
        crazyflie = self._sync_crazyflie.cf
        if crazyflie.link is not None:
            logger.info("Closing the radio link only, with no zero-thrust setpoint: the drone is possibly flying")
            crazyflie.link.close()
            crazyflie.link = None
        if crazyflie.incoming and crazyflie.incoming.is_alive():
            crazyflie.incoming.stop()
            crazyflie.incoming.join(timeout=1)
        # cflib's own close_link() calls this too: it tells SyncCrazyflie the link is closed.
        crazyflie.disconnected.call(crazyflie.link_uri)

    def is_deck_attached(self, *parameters: str) -> bool:
        """True if any of the deck parameters says the deck is attached."""
        for parameter in parameters:
            try:
                if int(self.crazyflie.param.get_value(parameter)) == 1:
                    return True
            except KeyError:
                pass  # this firmware doesn't know the parameter: not attached
        return False

    def write_drone_profile(self) -> None:
        """Write the drone profile's thrust base and velocity cap, and log what the drone reports back, unless taking
        over a flight (ADR-0061, ADR-0126)."""
        if self._take_over_flight:
            # The drone is possibly flying: a new thrust base would change its thrust at once.
            logger.info("Thrust base and velocity cap left as they are: the drone is possibly flying.")
            return
        param = self.crazyflie.param
        for complete_name, (label, value) in self._profile_parameters.items():
            group, name = complete_name.split(".")
            param.add_update_callback(group=group, name=name, cb=self._on_profile_parameter_reported)
            try:
                param.set_value(complete_name, value)
            except (KeyError, AttributeError):
                # cflib raises these for a parameter the firmware lacks or can't write, and once the link is
                # lost. The take-off warns and flies on without it.
                cause = "the link is closed" if self.crazyflie.link is None else "the firmware can't write it"
                logger.warning("%s not sent: %s.", label, cause)

    def _on_profile_parameter_reported(self, name: str, value: str) -> None:
        # cflib calls this on its background thread, inside its parameter writer: an exception here would block
        # every later parameter write. So the value is compared as text, never parsed.
        label, written_value = self._profile_parameters[name]
        is_confirmed = value == _get_reported_text(written_value)
        self._is_profile_parameter_confirmed[name] = is_confirmed
        if is_confirmed:
            logger.info("%s confirmed: the drone reports %s.", label, value)
        else:
            logger.warning("%s not confirmed: the drone reports %s, not %s.", label, value, written_value)

    def raise_if_lost(self) -> None:
        """Raise after a lost link, so the run ends with an error (ADR-0084)."""
        message = self._lost_link_message
        if message is None:
            return
        self._is_lost_link_raised = True
        raise ConnectionError(f"The radio link to the drone was lost: {message}")

    def _on_connection_lost(self, link_uri: str, message: str) -> None:
        # cflib calls this on whichever thread found the link error, the tick's included: store and log only.
        self._lost_link_message = str(message)
        logger.error("The radio link to the drone was lost: %s", message)
