"""Real-time EV charging control helpers extracted from coordinator.

Expose
    async def control_ev_charging(coordinator, now: datetime) -> None
which behaves exactly like the former ``AIOEMSCoordinator._control_ev_charging``.

This keeps the coordinator lean and makes the logic easier to unit-test.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import datetime
import logging

from homeassistant.util import dt as dt_util
from homeassistant.core import State  # local import

from .const import (
    EV_CHARGE_MODE_MANUAL,
    EV_CHARGE_MODE_FAST,
    EV_CHARGE_MODE_PV_ONLY,
    EV_CHARGE_MODE_ECO,
    EV_CHARGE_VOLT_ALL_PHASES,
    EV_SWITCH_OFF_CHARGER_AFTER_POWER_0_MINUTES,
    EV_SWITCH_OFF_BT_CONNECTION_AFTER_CHARGER_OFF_MINUTES,
)
from .config import get_entity_id

_LOGGER = logging.getLogger(__name__)

# -----------------------------------------------------------------------------
# Helper dataclass (snapshot of inputs used by the control loop)
# -----------------------------------------------------------------------------

@dataclass
class ControlInputs:
    now: datetime
    wallbox_status: str
    wallbox_waiting: str
    wallbox_charging: str

    grid_power: float
    wallbox_power: float
    battery_power: float
    battery_soc: float
    ev_soc: float
    solar_power: float
    house_power: float
    pv_converter_power_max: int

    ev_charge_power_min: int
    ev_charge_power_max: int
    ev_charge_power_step: int
    ev_charge_target_soc: int
    ev_charge_start_time: datetime | None
    ev_charge_target_next_morning_soc: int


# -----------------------------------------------------------------------------
# Public API
# -----------------------------------------------------------------------------

async def control_ev_charging(coordinator, now: datetime) -> None:
    """Periodic adjustment of the charger power based on the current state of the system."""

    charge_mode = coordinator.data.get("ev_charge_mode", EV_CHARGE_MODE_MANUAL)

    if charge_mode == EV_CHARGE_MODE_MANUAL:
        # Set ev_charging_active=False and stop control loops
        await _deactivate_ev_charging(coordinator, "MANUAL mode")
        return

    # Gather all sensor values and configuration needed for the control logic
    inputs = _gather_control_inputs(coordinator, now)

    if inputs.wallbox_status not in (inputs.wallbox_waiting, inputs.wallbox_charging):
        _LOGGER.debug("control_ev_charging: early exit: Wallbox status: %s ", inputs.wallbox_status)
        # Set ev_charging_active=False and stop control loop
        await _deactivate_ev_charging(coordinator, "Vehicle not connected")
        return

    _LOGGER.debug("control_ev_charging: ========= EV CHARGING CONTROL START =========")

    _LOGGER.debug(
        "control_ev_charging: Config: ev_charge_power_min=%s W, ev_charge_power_max=%s W, ev_charge_power_step=%s W | Grid=%sW | Wallbox=%sW | BatteryP=%sW | BatterySOC=%s%% | EVSOC=%s%% | Solar=%sW",
        inputs.ev_charge_power_min,
        inputs.ev_charge_power_max,
        inputs.ev_charge_power_step,
        inputs.grid_power,
        inputs.wallbox_power,
        inputs.battery_power,
        inputs.battery_soc,
        inputs.ev_soc,
        inputs.solar_power,
    )

    # Calculate surplus_power: the power that is provided by PV and not consumed elsewhere by house_power
    house_and_export_power = inputs.house_power + inputs.grid_power - inputs.battery_power
    house_and_export_power = max(min(house_and_export_power, inputs.pv_converter_power_max), 0)
    surplus_power = min(max(inputs.wallbox_power + house_and_export_power - inputs.house_power, 0), inputs.ev_charge_power_max)
    _LOGGER.debug("control_ev_charging: surplus_power=%sW, house_and_export_power=%sW, house_power=%sW, grid_power=%sW, battery_power=%sW",
                    surplus_power, house_and_export_power, inputs.house_power, inputs.grid_power, inputs.battery_power)

    target_power = 0
    target_soc = inputs.ev_charge_target_soc

    if charge_mode == EV_CHARGE_MODE_FAST:
        target_power = inputs.ev_charge_power_max
        target_soc = inputs.ev_charge_target_soc
    elif charge_mode == EV_CHARGE_MODE_PV_ONLY:
        target_power = surplus_power
        target_soc = inputs.ev_charge_target_soc
    elif charge_mode == EV_CHARGE_MODE_ECO:
        if inputs.ev_charge_start_time and now >= inputs.ev_charge_start_time:
            target_power = inputs.ev_charge_power_max
            target_soc = inputs.ev_charge_target_next_morning_soc
            _LOGGER.debug("control_ev_charging: mode=eco and ev_charge_start_time (%s) reached: set target_power to max",
                        inputs.ev_charge_start_time)
        else:
            # do the same as in EV_CHARGE_MODE_PV_ONLY
            target_power = surplus_power
            target_soc = inputs.ev_charge_target_soc

        # Apply damping to avoid oscillation between charging rates
        previous_power = coordinator.data.get("ev_charge_target_power_last_value", 0)
        if previous_power > 0:
            # avoid frequent switching between charging rates. Preference: apply less power
            if abs(target_power - previous_power) < inputs.ev_charge_power_step * 0.6:
                if target_power > previous_power:
                    target_power = previous_power
            else:
                # Move halfway toward the new target to prevent large jumps
                target_power = int(previous_power + (target_power - previous_power) * 0.5)

        _LOGGER.debug("control_ev_charging: after damping: previous_power=%sW, target_power=%sW",
                     previous_power, target_power)

    battery_soc_comfort = 0
    if inputs.wallbox_status == inputs.wallbox_charging:
        battery_soc_comfort = coordinator._cfg["battery_soc_comfort_l"]
    else:
        battery_soc_comfort = coordinator._cfg["battery_soc_comfort_h"]

    if target_power < inputs.ev_charge_power_min and inputs.battery_soc < battery_soc_comfort:
        _LOGGER.debug("control_ev_charging: target_power (%s) below ev_charge_power_min (%s) and battery_soc (%s) below comfort (%s), setting target_power to 0",
                     target_power, inputs.ev_charge_power_min, inputs.battery_soc, battery_soc_comfort)
        target_power = 0

    if target_power > 0:
        target_power = int(round(target_power / inputs.ev_charge_power_step)) * inputs.ev_charge_power_step
        target_power = max(min(target_power, inputs.ev_charge_power_max), inputs.ev_charge_power_min)
        _LOGGER.debug("control_ev_charging: After step rounding and clipping: target_power %s W", target_power)

    # Target SOC guard: prevent charging when target SOC is reached
    if inputs.ev_soc >= target_soc:
        target_power = 0
        await _deactivate_ev_charging(coordinator, f"Target SOC reached: {inputs.ev_soc}% >= {target_soc}%")
        # When charging is deactivated due to target SOC, skip applying charger power
        _LOGGER.debug("control_ev_charging: Final target power: %s W", target_power)
        _LOGGER.debug("control_ev_charging: ========= EV CHARGING CONTROL END =========")
        return

    # Activate charging if not already active - we want to keep the control loop running
    if not coordinator.data.get("ev_charging_active", False):
        _activate_ev_charging(coordinator, f"Starting charging control: SOC {inputs.ev_soc}% < target {target_soc}%")

    _LOGGER.debug("control_ev_charging: Final target power: %s W", target_power)
    await _apply_charger_power(coordinator, inputs, target_power)
    _LOGGER.debug("control_ev_charging: ========= EV CHARGING CONTROL END =========")

# -----------------------------------------------------------------------------
# Internal helpers
# -----------------------------------------------------------------------------

def _activate_ev_charging(coordinator, reason: str) -> None:
    """Activate EV charging and start control loop if not already active."""
    if not coordinator.data.get("ev_charging_active", False):
        coordinator.data["ev_charging_active"] = True
        _LOGGER.info("control_ev_charging: %s - setting ev_charging_active=True", reason)
        coordinator._start_control_ev_charging_loop()


async def _deactivate_ev_charging(coordinator, reason: str) -> None:
    """Deactivate EV charging and stop control loop if currently active."""
    if coordinator.data.get("ev_charging_active", False):
        coordinator.data["ev_charging_active"] = False
        await _switch_charger(coordinator, False)
        _LOGGER.info("control_ev_charging: %s - setting ev_charging_active=False", reason)
        coordinator._stop_control_ev_charging_loop()

def _gather_control_inputs(coordinator, now: datetime) -> ControlInputs:
    # Read wallbox status directly from entity state instead of coordinator.data
    # for better consistency with other input values
    wallbox_waiting = coordinator._cfg["wallbox_ev_waiting"]  # pylint: disable=protected-access
    wallbox_charging = coordinator._cfg["wallbox_ev_charging"]  # pylint: disable=protected-access

    def _float_state(key: str) -> float:
        state = coordinator.hass.states.get(get_entity_id(key))
        try:
            return float(state.state) if state else 0.0
        except (ValueError, TypeError):
            _LOGGER.warning("Could not parse %s value", key)
            return 0.0

    def _str_state(key: str) -> str:
        state = coordinator.hass.states.get(get_entity_id(key))
        return state.state if state else ""

    # Get wallbox status directly from entity state (more consistent with other inputs)
    wallbox_status = _str_state("wallbox_status")

    # Fall back to coordinator.data if entity not available
    if not wallbox_status:
        wallbox_status = coordinator.data.get("wallbox_status")

    grid_power = _float_state("grid_power")
    wallbox_power = _float_state("wallbox_power")
    battery_power = _float_state("battery_power")
    battery_soc = _float_state("battery_soc")

    # ``ev_soc`` only matters when a vehicle is connected or charging.
    if wallbox_status in (wallbox_waiting, wallbox_charging):
        ev_soc = _float_state("ev_soc")
    else:
        ev_soc = 0.0  # Not relevant while the EV is unplugged

    solar_power = _float_state("solar_power")
    house_power = _float_state("house_power")

    ev_charge_power_min = coordinator._cfg["ev_charge_power_min"]  # pylint: disable=protected-access
    ev_charge_power_max = coordinator._cfg["ev_charge_power_max"]  # pylint: disable=protected-access
    ev_charge_power_step = coordinator._cfg["ev_charge_power_step"]  # pylint: disable=protected-access
    pv_converter_power_max = coordinator._cfg["pv_converter_power_max"]  # pylint: disable=protected-access

    return ControlInputs(
        now=now,
        wallbox_status=wallbox_status,
        wallbox_waiting=wallbox_waiting,
        wallbox_charging=wallbox_charging,
        grid_power=grid_power,
        wallbox_power=wallbox_power,
        battery_power=battery_power,
        battery_soc=battery_soc,
        ev_soc=ev_soc,
        solar_power=solar_power,
        house_power=house_power,
        pv_converter_power_max=pv_converter_power_max,
        ev_charge_power_min=ev_charge_power_min,
        ev_charge_power_max=ev_charge_power_max,
        ev_charge_power_step=ev_charge_power_step,
        ev_charge_target_soc=coordinator.data["ev_charge_target_soc"],
        ev_charge_start_time=coordinator.data.get("ev_charge_start_time"),
        ev_charge_target_next_morning_soc=coordinator.data.get("ev_target_next_morning_soc"),
    )


async def _apply_charger_power(coordinator, inputs: ControlInputs, target_power: int) -> None:
    # --- reopen BLE link if control is needed -----------------
    if (
        inputs.wallbox_power > 0
        or inputs.wallbox_status == inputs.wallbox_charging
        or target_power > 0
    ):
        if not await _safe_set_switch(coordinator, "ev_bt_connection_switch", True):
            _LOGGER.error("_apply_charger_power: BT link could not be reopened - charger commands may fail")
            return
        _LOGGER.debug("_apply_charger_power: Re-opened BT connection; waiting 5s for link")
        await asyncio.sleep(5)

    previous_power = coordinator.data.get("ev_charge_target_power_last_value", 0)
    coordinator.data["ev_charge_target_power_last_value"] = target_power

    ev_charge_amp_entity = get_entity_id("ev_charge_amp")
    ev_wake_up_button_entity = get_entity_id("ev_wake_up")

    # Handle zero power case with hysteresis protection
    if target_power == 0:
        now = dt_util.utcnow()
        elapsed_minutes = 0
        if coordinator.data.get("ev_charger_power_0_time", None) is None:
            coordinator.data["ev_charger_power_0_time"] = now
        else:
            elapsed_minutes = (now - coordinator.data["ev_charger_power_0_time"]).total_seconds() / 60

        # Turn off charger after hysteresis delay to prevent frequent switching
        if elapsed_minutes > EV_SWITCH_OFF_CHARGER_AFTER_POWER_0_MINUTES:
            # Only switch off if the wallbox is actually charging
            if inputs.wallbox_status == inputs.wallbox_charging:
                await _switch_charger(coordinator, False)
                _LOGGER.info("_apply_charger_power: target_power==0, Switched Off charger")
            else:
                _LOGGER.debug("_apply_charger_power: target_power==0, but wallbox not charging, skipping charger switch off")
        else:
            _LOGGER.debug("_apply_charger_power: target_power==0, but hysteresis delay not reached, keeping charger on for another %s minutes", EV_SWITCH_OFF_CHARGER_AFTER_POWER_0_MINUTES - elapsed_minutes)
        return

    # Handle positive power case
    if inputs.wallbox_power == 0:
        from homeassistant.exceptions import HomeAssistantError  # local import
        try:
            await coordinator.hass.services.async_call("button", "press", {"entity_id": ev_wake_up_button_entity}, blocking=True)
            _LOGGER.debug("_apply_charger_power: Sending EV wake-up button press")
        except HomeAssistantError as exc:
            _LOGGER.warning("_apply_charger_power: Unable to send EV wake-up button press (%s)", exc)

    # Only switch on if the wallbox is not already charging
    if inputs.wallbox_status != inputs.wallbox_charging:
        await _switch_charger(coordinator, True)
    else:
        _LOGGER.debug("_apply_charger_power: target_power>0, but wallbox already charging, skipping charger switch on")

    ev_charge_volt_all_phases = EV_CHARGE_VOLT_ALL_PHASES
    amps = int(round(target_power / ev_charge_volt_all_phases))

    await coordinator.hass.services.async_call(
        "number",
        "set_value",
        {"entity_id": ev_charge_amp_entity, "value": amps},
        blocking=True,
    )

    _LOGGER.info("Charger power changed: target_power=%s W, amps=%s", target_power, amps)


async def _switch_charger(coordinator, turn_on: bool) -> None:
    from homeassistant.exceptions import HomeAssistantError  # local import

    try:
        # Bring back BLE first
        if not await _safe_set_switch(coordinator, "ev_bt_connection_switch", True):
            _LOGGER.error("_switch_charger: Unable to ensure BT link before turning charger ON")
            return
        _LOGGER.debug("_switch_charger: BT connection ON; waiting 5s")
        await asyncio.sleep(5)
    except HomeAssistantError as exc:
        _LOGGER.warning("_switch_charger: Unable to switch BT on (%s)", exc)

    # Detect mismatch between charger-switch state and actual measured power and fix it
    try:
        charger_entity_id = get_entity_id("ev_charger_switch")
        wallbox_status_entity = get_entity_id("wallbox_status")

        charger_state = coordinator.hass.states.get(charger_entity_id)
        wallbox_status_state = coordinator.hass.states.get(wallbox_status_entity)

        charger_is_on = charger_state.state == "on" if charger_state else None
        wallbox_status = wallbox_status_state.state if wallbox_status_state else ""

        wallbox_charging = coordinator._cfg["wallbox_ev_charging"]  # pylint: disable=protected-access

        mismatch = False
        if charger_is_on is True and wallbox_status != wallbox_charging:
            mismatch = True
        elif charger_is_on is False and wallbox_status == wallbox_charging:
            mismatch = True

        if mismatch:
            from homeassistant.exceptions import HomeAssistantError  # local import

            _LOGGER.warning(
                "_switch_charger: Detected mismatch (switch %s, wallbox status '%s') - attempting recovery",
                "ON" if charger_is_on else "OFF",
                wallbox_status,
            )

            # 1) Wake up the EV so that it is ready to receive commands
            try:
                ev_wake_up_button_entity = get_entity_id("ev_wake_up")
                await coordinator.hass.services.async_call(
                    "button",
                    "press",
                    {"entity_id": ev_wake_up_button_entity},
                    blocking=True,
                )
                _LOGGER.debug("_switch_charger: Sent EV wake-up button press")
            except HomeAssistantError as exc:
                _LOGGER.warning("_switch_charger: Unable to wake EV (%s)", exc)

            await asyncio.sleep(10)

            # 2) Toggle charger to the opposite state first
            await _safe_set_switch(coordinator, "ev_charger_switch", not turn_on)
            await asyncio.sleep(2)
            # Note: we intentionally continue – the regular ON/OFF sequence
            # below will now set the intended final state.

    except Exception as exc:
        _LOGGER.error("_switch_charger: Error during mismatch detection - %s", exc)

    # BLE link ensured; proceed with turning charger on/off
    if turn_on:
        # Turning charger On
        try:
            if not await _safe_set_switch(coordinator, "ev_charger_switch", True):
                _LOGGER.error("_switch_charger: Failed to turn charger ON")
                return
            coordinator.data["ev_charger_switched_off_time"] = None
            _LOGGER.debug("_switch_charger: Switched charger On")
        except HomeAssistantError as exc:
            _LOGGER.warning("_switch_charger: Unable to switch charger On (%s)", exc)
        return
    else:
        # Turning charger Off
        try:
            # 1) make sure BT link is ON so we can talk to the charger
            if not await _safe_set_switch(coordinator, "ev_bt_connection_switch", True):
                _LOGGER.error("_switch_charger: Unable to ensure BT link for charger OFF sequence")
                return
            _LOGGER.debug("_switch_charger: BT connection ON; waiting 5s")
            await asyncio.sleep(5)
            # 2) now switch charger Off
            if not await _safe_set_switch(coordinator, "ev_charger_switch", False):
                _LOGGER.error("_switch_charger: Failed to turn charger OFF")
                return
            _LOGGER.debug("_switch_charger: Switched charger OFF")

            # Set the time when charger was turned off
            coordinator.data["ev_charger_switched_off_time"] = dt_util.utcnow()

            # Create a background task to handle the delayed BT disconnection
            async def delayed_bt_disconnect():
                try:
                    _LOGGER.debug("_switch_charger: Waiting %d minutes before turning off BT connection",
                                EV_SWITCH_OFF_BT_CONNECTION_AFTER_CHARGER_OFF_MINUTES)
                    await asyncio.sleep(EV_SWITCH_OFF_BT_CONNECTION_AFTER_CHARGER_OFF_MINUTES * 60)

                    # Check if we still need to disconnect (charger might have been turned on again)
                    if coordinator.data.get("ev_charger_switched_off_time") is not None:
                        if not await _safe_set_switch(coordinator, "ev_bt_connection_switch", False):
                            _LOGGER.error("_switch_charger: Failed to switch BT off after delay")
                            return
                        _LOGGER.debug("_switch_charger: Switched BT connection off")
                except Exception as exc:
                    _LOGGER.error("_switch_charger: Error in delayed BT disconnect: %s", exc)

            # Start the background task
            coordinator.hass.async_create_task(delayed_bt_disconnect())

        except HomeAssistantError as exc:
            _LOGGER.warning("_switch_charger: Unable to switch charger off (%s)", exc)


async def _safe_set_switch(coordinator, switch_name: str, state_on: bool) -> bool:
    """Ensure a HA switch entity reaches the requested state.
    Returns True when the service call was executed, False when the entity is missing or the change failed.
    """
    if not switch_name:
        _LOGGER.error("_safe_set_switch: switch_name is empty")
        return False

    entity_id = get_entity_id(switch_name)
    if entity_id is None:
        _LOGGER.error("_safe_set_switch: unable to resolve entity from key %s", switch_name)
        return False

    ha_state = coordinator.hass.states.get(entity_id)
    if ha_state is None:
        _LOGGER.error("_safe_set_switch: entity %s not found in state machine", entity_id)
        return False

    desired_str = "on" if state_on else "off"
    if ha_state.state == desired_str:
        return True  # already ok, nothing to do

    from homeassistant.exceptions import HomeAssistantError  # local import

    try:
        await coordinator.hass.services.async_call(
            "switch",
            f"turn_{desired_str}",
            {"entity_id": entity_id},
            blocking=True,
        )
        _LOGGER.debug("_safe_set_switch: %s → %s", entity_id, desired_str)
        return True
    except HomeAssistantError as exc:
        _LOGGER.error("_safe_set_switch: failed to set %s to %s (%s)", entity_id, desired_str, exc)
        return False
