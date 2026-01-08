"""EV charge target calculation helpers extracted from coordinator.

Public async helper: ``calc_ev_charge_targets`` which mutates the passed
coordinator's ``data`` dict in place.
"""

from __future__ import annotations

from datetime import datetime, timedelta
import logging
import math
from typing import Any, Optional
from dataclasses import dataclass

from homeassistant.util import dt as dt_util

from .const import (
    EV_CHARGE_MODE_MANUAL,
    EV_CHARGE_MODE_FAST,
    EV_CHARGE_MODE_PV_ONLY,
    EV_CHARGE_MODE_ECO,
    EV_CHARGE_ECO_TOD_DEFAULT,
    EV_CHARGE_ECO_START_TIME_TOD,
)
from .utils import validate_hhmm
from .config import get_entity_id

_LOGGER = logging.getLogger(__name__)

# -----------------------------------------------------------------------------
# Helper structures
# -----------------------------------------------------------------------------

@dataclass
class EcoInputs:
    """Container for all validated inputs required for ECO scheduling."""

    target_soc: int
    current_soc: float
    kwh_per_pct: float
    power_max: float
    tod_str: str
    eco_start_time_tod: str
    end_time_utc: datetime
    end_time_local: datetime
    price_forecast_state: Any

# -----------------------------------------------------------------------------
# Public API – called by coordinator
# -----------------------------------------------------------------------------

async def calc_ev_charge_targets(coordinator, now: datetime) -> None:
    """Compute charge window + start time and persist in coordinator.data."""

    evcharge_mode = coordinator.data.get("ev_charge_mode")

    # Get wallbox status directly from entity state for consistency
    wallbox_state = coordinator.hass.states.get(get_entity_id("wallbox_status"))
    wallbox_status = wallbox_state.state if wallbox_state else coordinator.data.get("wallbox_status")

    # Skip when vehicle not connected
    if wallbox_status not in (
        coordinator._cfg["wallbox_ev_waiting"],  # pylint: disable=protected-access
        coordinator._cfg["wallbox_ev_charging"],  # pylint: disable=protected-access
    ):
        _LOGGER.debug(
            "calc_ev_charge_targets: Skip calc_ev_charge_targets – wallbox_status=%s (not waiting/charging)",
            wallbox_status,
        )
        coordinator.data["ev_charge_start_time"] = None
        return

    # Initial defaults
    ev_charge_start: Optional[datetime] = None
    soc_delta = 0
    kwh_needed = 0.0
    hours_needed = 0.0
    hours = 0
    cost = 0.0

    if evcharge_mode == EV_CHARGE_MODE_MANUAL:
        _LOGGER.debug("calc_ev_charge_targets: No targets in manual mode")

    elif evcharge_mode in (EV_CHARGE_MODE_FAST, EV_CHARGE_MODE_PV_ONLY):
        _LOGGER.debug(
            "calc_ev_charge_targets: calc_ev_charge_targets for %s: ev_charge_target_soc=%s%%",
            evcharge_mode,
            coordinator.data["ev_charge_target_soc"],
        )

    elif evcharge_mode == EV_CHARGE_MODE_ECO:
        inputs = _gather_eco_inputs(coordinator, now)
        if inputs:
            soc_delta = max(inputs.target_soc - inputs.current_soc, 0)
            kwh_needed = soc_delta * inputs.kwh_per_pct
            hours_needed = kwh_needed * 1000 / inputs.power_max if inputs.power_max else 0

            _LOGGER.debug(
                "calc_ev_charge_targets: Charge requirements: need %.1f%% SOC increase (%.2f kWh) over %.2f h at %.0f W, target end=%s (loc=%s)",
                soc_delta,
                kwh_needed,
                hours_needed,
                inputs.power_max,
                inputs.end_time_utc,
                inputs.end_time_local,
            )

            try:
                start_time_hhmm = inputs.eco_start_time_tod
                try:
                    start_hour, start_minute = map(int, start_time_hhmm.split(":"))
                    earliest_start_local = dt_util.as_local(now).replace(
                        hour=start_hour, minute=start_minute, second=0, microsecond=0
                    )
                    earliest_start_time = dt_util.as_utc(earliest_start_local)

                    if earliest_start_time > inputs.end_time_utc:
                        earliest_start_time -= timedelta(days=1)

                    if earliest_start_time < now:
                        earliest_start_time = now
                except (ValueError, AttributeError):
                    earliest_start_time = now

                _LOGGER.debug(
                    "calc_ev_charge_targets: Looking for best prices in between %s and %s (local time)",
                    dt_util.as_local(earliest_start_time).strftime("%Y-%m-%d %H:%M"),
                    dt_util.as_local(inputs.end_time_utc).strftime("%Y-%m-%d %H:%M"),
                )

                price_time_pairs = coordinator._get_price_list(  # pylint: disable=protected-access
                    inputs.price_forecast_state,
                    time_start=earliest_start_time,
                    time_end=inputs.end_time_utc,
                    cost_at_no_forecast=0.20,
                )

                window_len = max(int(math.ceil(hours_needed)), 1)

                if len(price_time_pairs) < window_len:
                    ev_charge_start = inputs.end_time_utc - timedelta(hours=hours_needed)
                else:
                    ev_charge_start, hours, cost = coordinator._find_cheapest_charging_window(  # pylint: disable=protected-access
                        price_time_pairs, window_len
                    )
                    if ev_charge_start is None:
                        ev_charge_start = inputs.end_time_utc - timedelta(hours=hours_needed)
            except Exception as exc:  # pragma: no cover
                _LOGGER.warning("calc_ev_charge_targets: ECO calc failed: %s", exc)
                ev_charge_start = inputs.end_time_utc - timedelta(hours=hours_needed)

            coordinator.data["ev_charge_start_time"] = ev_charge_start

            _LOGGER.debug(
                "calc_ev_charge_targets: ECO targets: ΔSOC=%.1f%% kWh=%.2f hours=%.2f | start=%s local=%s | window=%.1fh cost=%.2f",
                soc_delta,
                kwh_needed,
                hours_needed,
                ev_charge_start,
                dt_util.as_local(ev_charge_start).strftime("%Y-%m-%d %H:%M"),
                hours,
                cost,
            )

    coordinator.data["ev_charge_start_time"] = ev_charge_start
    _LOGGER.debug("calc_ev_charge_targets: data=%s", coordinator.data)

# -----------------------------------------------------------------------------
# Internal helpers
# -----------------------------------------------------------------------------

def _gather_eco_inputs(coordinator, now: datetime) -> Optional[EcoInputs]:
    ev_target_soc = coordinator.data.get("ev_charge_target_soc", 0)
    if ev_target_soc <= 0:
        return None

    tod_str = coordinator.data.get("ev_charge_eco_tod", "") or EV_CHARGE_ECO_TOD_DEFAULT
    if not validate_hhmm(tod_str):
        return None

    ev_soc_state = coordinator.hass.states.get(get_entity_id("ev_soc"))
    if not ev_soc_state or ev_soc_state.state is None:
        return None

    current_soc = float(ev_soc_state.state)
    if current_soc < 0:
        return None

    ev_kwh_per_soc_percent = coordinator._cfg["ev_kwh_per_soc_percent"]  # pylint: disable=protected-access
    ev_charge_power_max = coordinator._cfg["ev_charge_power_max"]  # pylint: disable=protected-access

    energy_cost_forecast_state = coordinator.hass.states.get(get_entity_id("energy_cost_forecast"))
    if not energy_cost_forecast_state:
        return None

    try:
        eco_time = datetime.strptime(tod_str, "%H:%M").time()
        local_target = dt_util.as_local(now).replace(hour=eco_time.hour, minute=eco_time.minute, second=0, microsecond=0)
        if local_target <= dt_util.as_local(now):
            local_target += timedelta(days=1)
        ev_charge_end = dt_util.as_utc(local_target)
    except Exception:  # pragma: no cover – should not happen due to validation
        return None

    return EcoInputs(
        target_soc=ev_target_soc,
        current_soc=current_soc,
        kwh_per_pct=ev_kwh_per_soc_percent,
        power_max=ev_charge_power_max,
        tod_str=tod_str,
        eco_start_time_tod=EV_CHARGE_ECO_START_TIME_TOD,
        end_time_utc=ev_charge_end,
        end_time_local=local_target,
        price_forecast_state=energy_cost_forecast_state,
    )