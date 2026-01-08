"""The AIO-EMS coordinator."""
from datetime import datetime, timedelta
import logging
from typing import Any, Dict, Optional, Union, Tuple

from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from .const import (
    BATTERY_MODE_STANDARD,
    BATTERY_MODE_ECONOMIC,
    BATTERY_MODE_GRID_SUPPORT,
    BATTERY_MODES,
    EV_CHARGE_MODE_MANUAL,
    EV_CHARGE_MODE_FAST,
    EV_CHARGE_MODE_PV_ONLY,
    EV_CHARGE_MODE_ECO,
    EV_CHARGE_MODES,
    EV_TARGET_SOC_ENTITY_ID,
    EV_CHARGE_MODE_ENTITY_ID,
    BATTERY_MODE_ENTITY_ID,
    FORECAST_FREQUENCY,
    CONTROL_FREQUENCY,
    EV_CHARGE_ECO_TOD_DEFAULT,
    EV_TARGET_SOC_DEFAULT,
    EV_TARGET_NEXT_MORNING_SOC_DEFAULT,
    USER_CONF,
)
from .config import get_entity_id
from .utils import validate_hhmm

_LOGGER = logging.getLogger(__name__)

# ------------------------------------------------------------------
# Helper structures / functions
# ------------------------------------------------------------------

class AIOEMSCoordinator(DataUpdateCoordinator):
    """AIO-EMS coordinator."""

    def __init__(self, hass: HomeAssistant, api_client=None) -> None:
        """Initialize coordinator."""
        # Use a dedicated sub-logger for the DataUpdateCoordinator itself and raise its
        # level to INFO so that the high-frequency debug line
        #   "Finished fetching <name> data in X seconds (success: True)"
        # emitted by Home Assistant core is silenced, while we keep the normal
        # module-level logger (``_LOGGER``) at its default level to preserve
        # meaningful debug statements implemented in this file.
        update_logger = logging.getLogger(__name__ + ".update")
        update_logger.setLevel(logging.INFO)

        super().__init__(
            hass,
            update_logger,
            name="AIO-EMS Coordinator",
            update_interval=timedelta(seconds=CONTROL_FREQUENCY),
        )
        self.hass = hass
        self.api_client = api_client  # kept for backward-compatibility
        self._setup_state()
        self._setup_entity_listeners()
        # Track last time we executed the forecast routine
        self._last_forecast_run: Optional[datetime] = None

        # Set up regular control loop with an explicit scheduled task
        self._setup_control_ev_charging_loop()

        # Set up hourly forecast/calculation loop
        self._setup_calculate_ev_charge_targets_loop()

        # Cache static user-config values (read once)
        self._cfg = USER_CONF.copy()

    def _setup_state(self) -> None:
        """Set up initial state."""
        self.data = {
            "ev_charge_mode": EV_CHARGE_MODE_MANUAL,  # Default mode
            "battery_mode": BATTERY_MODE_STANDARD,  # Default to standard mode
            "wallbox_status": None,  # Will be updated from sensor state
            "ev_charge_target_soc": EV_TARGET_SOC_DEFAULT,
            "ev_charge_start_time": None,
            "ev_target_next_morning_soc": EV_TARGET_NEXT_MORNING_SOC_DEFAULT,
            "ev_charge_target_power_last_value": 0,
            "ev_charger_power_0_time": None,  # Timestamp when charger was last turned off
            "ev_charger_switched_off_time": None,  # Timestamp when charger was last turned off
            "ev_charging_active": False,  # Default: no active charging
        }

        # Store control loop references for dynamic control
        self._control_ev_charging_loop_unsub = None
        self._calculate_ev_charge_targets_loop_unsub = None

    def _setup_entity_listeners(self) -> None:
        """Set up entity listeners."""
        # Define the entities we want to monitor
        monitored_entities = [
            EV_CHARGE_MODE_ENTITY_ID,
            BATTERY_MODE_ENTITY_ID,
            EV_TARGET_SOC_ENTITY_ID,
            get_entity_id("wallbox_status"),
            get_entity_id("pv_forecast"),
            get_entity_id("energy_cost_forecast"),
        ]

        @callback
        def handle_state_change(event: Dict[str, Any]) -> None:
            """Handle state changes for monitored entities."""
            entity_id = event.data.get("entity_id")
            if entity_id in monitored_entities:
                self._handle_entity_change(event)

        # Register the listener for all monitored entities
        self.hass.bus.async_listen("state_changed", handle_state_change)

    @callback
    def _handle_entity_change(self, event: Dict[str, Any]) -> None:
        """Handle entity state changes."""
        entity_id = event.data.get("entity_id")
        new_state = event.data.get("new_state")
        if not entity_id or not new_state or new_state.state is None:
            return

        # Track if this is an important change that should trigger immediate control
        is_important_change = False

        if entity_id == EV_CHARGE_MODE_ENTITY_ID:
            # Persist new mode in coordinator
            self.data["ev_charge_mode"] = new_state.state
            is_important_change = True
        elif entity_id == get_entity_id("wallbox_status"):
            self.data["wallbox_status"] = new_state.state

            # If the vehicle has been unplugged we get the special disconnected
            # status code.  In that moment we should cancel any pending schedule
            # and make sure the charger is turned off so we do not try to
            # charge when the car is away.
            if new_state.state == self._cfg["wallbox_ev_disconnected"]:
                _LOGGER.debug("EV disconnected – clearing schedule and turning charger off")

                # Clear scheduling / control data
                self.data["ev_charge_start_time"] = None
                self.data["ev_charge_target_power_last_value"] = 0

                # Ensure charger is off (fire and forget)
                self.hass.async_create_task(self._switch_charger(False))

            is_important_change = True
        elif entity_id == BATTERY_MODE_ENTITY_ID:
            self.data["battery_mode"] = new_state.state
            is_important_change = True
        elif entity_id == EV_TARGET_SOC_ENTITY_ID:
            # User requested different target SOC via number entity
            try:
                self.data["ev_charge_target_soc"] = int(float(new_state.state))
                is_important_change = True
            except (ValueError, TypeError):
                pass  # Ignore invalid entries

        # Re-calculate targets asynchronously so UI updates are immediate and
        # charging control does not have to wait for the next scheduled run.
        self.hass.async_create_task(self._async_recalculate_and_update(is_important_change))

    async def _async_recalculate_and_update(self, run_control: bool = False) -> None:
        """Re-calculate forecasts and notify listeners."""
        now = dt_util.utcnow()

        # Calculate EV charge targets
        await self._calculate_ev_charge_targets(now)

        # Trigger control immediately if this was an important change
        if run_control:
            _LOGGER.debug("Running immediate control due to important state change")
            await self._control_ev_charging(now)

    def _setup_control_ev_charging_loop(self) -> None:
        """Set up control loop management (but don't start it yet)."""
        # Don't register the timer immediately - only when charging becomes active
        self._control_ev_charging_loop_unsub = None

    def _start_control_ev_charging_loop(self) -> None:
        """Start the control loop timer when charging becomes active."""
        if self._control_ev_charging_loop_unsub is not None:
            return  # Already running

        async def control_loop_callback(_now):
            """Callback for control loop."""
            _LOGGER.debug("Running scheduled control loop")
            await self._control_ev_charging(dt_util.utcnow())

        # Schedule regular control runs
        import homeassistant.helpers.event as event
        self._control_ev_charging_loop_unsub = event.async_track_time_interval(
            self.hass,
            control_loop_callback,
            timedelta(seconds=CONTROL_FREQUENCY)
        )
        _LOGGER.debug("Started EV charging control loop")

    def _stop_control_ev_charging_loop(self) -> None:
        """Stop the control loop timer when charging is completed/inactive."""
        if self._control_ev_charging_loop_unsub is not None:
            self._control_ev_charging_loop_unsub()
            self._control_ev_charging_loop_unsub = None
            _LOGGER.debug("Stopped EV charging control loop")

    def _setup_calculate_ev_charge_targets_loop(self) -> None:
        """Set up recurring forecast calculation loop."""
        async def forecast_loop_callback(_now):
            """Callback for forecast loop."""
            _LOGGER.debug("Running scheduled forecast calculation")
            await self._calculate_ev_charge_targets(dt_util.utcnow())

        # Schedule hourly forecast calculations using the correct helpers reference
        import homeassistant.helpers.event as event
        self._calculate_ev_charge_targets_loop_unsub = event.async_track_time_interval(
            self.hass,
            forecast_loop_callback,
            timedelta(seconds=FORECAST_FREQUENCY)
        )

    async def _async_update_data(self) -> Optional[Dict[str, Any]]:
        """Periodic coordinator update that ties everything together."""
        try:
            # No external backend – just return current state snapshot
            return self.data
        except Exception as error:
            _LOGGER.error("Error updating data: %s", error)
            raise HomeAssistantError("Error updating data") from error

    # ------------------------------------------------------------------
    # Forecast-level calculations: calulate target values that will be seeked by the control loop
    # ------------------------------------------------------------------
    async def _calculate_ev_charge_targets(self, now: datetime) -> None:
        """Delegate to standalone implementation in calc_ev_charge_targets.py"""
        from .calc_ev_charge_targets import calc_ev_charge_targets as _calc

        await _calc(self, now)

    # ------------------------------------------------------------------
    # Real-time control loop (delegated to helper module)
    # ------------------------------------------------------------------
    async def _control_ev_charging(self, now: datetime) -> None:
        """Delegate to standalone implementation in control_ev_charging.py"""
        from .control_ev_charging import control_ev_charging as _ctrl

        await _ctrl(self, now)

    # ------------------------------------------------------------------
    # Helpers – interaction with HA services/entities
    # ------------------------------------------------------------------
    async def _switch_charger(self, turn_on: bool) -> None:
        from .control_ev_charging import _switch_charger as _real
        await _real(self, turn_on)

    # ------------------------------------------------------------------
    # Helper functions
    # ------------------------------------------------------------------
    async def async_shutdown(self) -> None:
        """Clean up resources when coordinator is shut down."""
        if self._control_ev_charging_loop_unsub:
            self._control_ev_charging_loop_unsub()
            self._control_ev_charging_loop_unsub = None

        if self._calculate_ev_charge_targets_loop_unsub:
            self._calculate_ev_charge_targets_loop_unsub()
            self._calculate_ev_charge_targets_loop_unsub = None

        _LOGGER.debug("Coordinator control loops unsubscribed")

    # ------------------------------------------------------------------
    # Price-forecast helper methods
    # ------------------------------------------------------------------

    def _get_price_list(
        self,
        energy_cost_forecast_state,
        *,
        time_start: Optional[datetime] = None,
        time_end: Optional[datetime] = None,
        cost_at_no_forecast: float = 0.20,
    ):
        """Return list of (start_datetime, price) tuples within a given range.
        """

        if not energy_cost_forecast_state:
            return []

        price_data = energy_cost_forecast_state.attributes.get("data", [])
        if not price_data:
            return []

        result: list[Tuple[datetime, float]] = []

        # If no explicit start time is given, default to first entry
        if time_start is None and price_data:
            first_entry = price_data[0]
            if "start_time" in first_entry:
                time_start = dt_util.parse_datetime(first_entry["start_time"])

        for entry in price_data:
            if "start_time" not in entry or "end_time" not in entry:
                continue
            entry_time_start = dt_util.parse_datetime(entry["start_time"])
            entry_time_end = dt_util.parse_datetime(entry["end_time"])
            if time_end and entry_time_start >= time_end:
                continue
            if time_start and entry_time_end <= time_start:
                continue
            price = entry.get("price_per_kwh")
            if price is None:
                continue
            result.append((entry_time_start, price))

        # Fill gaps at start/end so every hour in range has a value
        if result and time_start and time_end:
            first_time = result[0][0]
            if first_time > time_start:
                current = time_start.replace(minute=0, second=0, microsecond=0)
                while current < first_time:
                    result.insert(0, (current, cost_at_no_forecast))
                    current += timedelta(hours=1)

            last_time = result[-1][0]
            while last_time + timedelta(hours=1) < time_end:
                last_time += timedelta(hours=1)
                result.append((last_time, cost_at_no_forecast))

        return result

    def _find_cheapest_charging_window(
        self, price_time_pairs: list[Tuple[datetime, float]], window_len: int
    ) -> Tuple[Optional[datetime], int, float]:
        """Return the cheapest consecutive *window_len*-hour window.
        Returns a tuple of (start_datetime, hours_in_window, total_cost).
        """

        if len(price_time_pairs) < window_len:
            if not price_time_pairs:
                return None, 0, 0
            start_time = price_time_pairs[0][0]
            hours = len(price_time_pairs)
            cost = sum(pair[1] for pair in price_time_pairs)
            return start_time, hours, cost

        best_cost = float("inf")
        best_idx = None
        for idx in range(len(price_time_pairs) - window_len + 1):
            window_cost = sum(
                pair[1] for pair in price_time_pairs[idx : idx + window_len]
            )
            if window_cost < best_cost:
                best_cost = window_cost
                best_idx = idx
        if best_idx is not None:
            return price_time_pairs[best_idx][0], window_len, best_cost
        return None, 0, 0
