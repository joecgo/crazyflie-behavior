# pyright: basic
# Basic mode because cflib has no type hints (ADR-0004). Everything this module
# exposes is fully typed; the looseness stays inside this file.
"""The Crazyflie adapter's radio link: opening and closing it, the decks and the lost link (ADR-0093).

Makes and owns cflib's `SyncCrazyflie`, a new one for each link.
"""

import logging
from typing import ClassVar

import cflib.crtp
from cflib.crazyflie import Crazyflie
from cflib.crazyflie.syncCrazyflie import SyncCrazyflie

from crazyflie_behavior.drone.crazyflie.adapter_tuning import LinkTuning
from crazyflie_behavior.drone.crazyflie.time_limit import run_with_time_limit
from crazyflie_behavior.timing.clock import Clock

logger = logging.getLogger(__name__)


class CrazyflieLink:
    """One radio link to a Crazyflie: opening and closing it, the decks and the lost link (ADR-0093). It opens once: the
    next `connect()` makes a new one."""

    _are_drivers_initialized: ClassVar[bool] = False
    """On the class, not each link: `connect()` builds a new link, and cflib's driver list is one for the program."""

    def __init__(
        self,
        clock: Clock,
        uri: str,
        cache_directory: str,
        *,
        link_tuning: LinkTuning,
    ) -> None:
        self._clock = clock
        self._link_tuning = link_tuning
        self._sync_crazyflie = SyncCrazyflie(uri, cf=Crazyflie(rw_cache=cache_directory))
        self._lost_link_message: str | None = None
        """cflib's message for a lost link (ADR-0084). Written on whichever thread cflib reports it from."""
        self._is_lost_link_raised = False
        """A snapshot or a wait has raised for the lost link, so `disconnect()` doesn't raise for it again."""

    @property
    def crazyflie(self) -> Crazyflie:
        """The link's cflib `Crazyflie`, from before it opens until after it closes."""
        return self._sync_crazyflie.cf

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
        # Before the link opens, so no lost link goes unheard (ADR-0084).
        self.crazyflie.connection_lost.add_callback(self._on_connection_lost)
        # cflib's blocking steps each get a time limit, waited for in short
        # slices so the interrupt signal gets through, even on Windows (ADR-0029).
        run_with_time_limit(
            "Opening the link",
            self._sync_crazyflie.open_link,  # raises if it can't connect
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
            self._sync_crazyflie.wait_for_params,
            self._link_tuning.parameters_time_limit,
            advice="The link may have dropped: check the Crazyflie is still switched on.",
            clock=self._clock,
        )

    @staticmethod
    def _init_drivers_once() -> None:
        # cflib.crtp.init_drivers() appends to a global driver list on every call,
        # so a second call would register every driver twice. The flag is the class's, so a second
        # link in the same program knows about the first one.
        if not CrazyflieLink._are_drivers_initialized:
            cflib.crtp.init_drivers()
            CrazyflieLink._are_drivers_initialized = True

    def close(self, *, radio_link_only: bool) -> None:
        """Close the link, only its radio link when `radio_link_only` (ADR-0038). Blocks.

        A full close has a time limit (cflib's own has none): past it, the close is abandoned with a warning."""
        if radio_link_only:
            # The drone is possibly flying: cflib's close_link() would drop it (ADR-0038).
            self.close_radio_link_only()
            return
        try:
            run_with_time_limit(
                "Closing the link",
                # A link lost during the close can leave its wait with no end.
                self._sync_crazyflie.close_link,
                self._link_tuning.close_link_time_limit,
                advice="Abandoned: the drone is on the floor, and the Crazyradio is freed when the program exits.",
                clock=self._clock,
                # No on_abandon calling close_radio_link_only(): that close has no time limit, and could hang in the
                # same wait as the stuck close.
            )
        except TimeoutError as error:
            # Only the time limit's error is caught: the close's own error, or a sim clock failing the test, still
            # propagates.
            logger.warning("%s", error)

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
        crazyflie = self.crazyflie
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
