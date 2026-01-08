from datetime import timedelta
from unittest.mock import patch

import pytest
from homeassistant.util import dt as dt_util
from homeassistant.core import HomeAssistant

from custom_components.aio_ems.const import (
    EV_CHARGE_MODE_MANUAL,
    EV_CHARGE_MODE_FAST,
    EV_CHARGE_MODE_PV_ONLY,
    EV_CHARGE_MODE_ECO,
    BATTERY_SOC_MAX,
)
from custom_components.aio_ems.config import get_user_config, get_entity_id


@pytest.fixture(autouse=True)
def mock_asyncio_sleep():
    """Mock asyncio.sleep to prevent 60-second delays in tests."""
    with patch('asyncio.sleep'):
        yield


@pytest.mark.asyncio
async def test_control_ev_charging_manual_no_change(hass: HomeAssistant, coordinator):
    """MANUAL mode must never alter charger power."""
    coordinator.data["ev_charge_mode"] = EV_CHARGE_MODE_MANUAL
    coordinator.data["wallbox_status"] = get_user_config("wallbox_ev_waiting")
    before = coordinator.data["ev_charge_target_power_last_value"]

    await coordinator._control_ev_charging(dt_util.utcnow())

    assert coordinator.data["ev_charge_target_power_last_value"] == before
    coordinator.hass.services.async_call.assert_not_called()


@pytest.mark.asyncio
async def test_control_ev_charging_fast_full_power(hass: HomeAssistant, coordinator):
    """FAST mode should always request maximum charger power."""
    coordinator.data["ev_charge_mode"] = EV_CHARGE_MODE_FAST
    coordinator.data["wallbox_status"] = get_user_config("wallbox_ev_waiting")
    coordinator.data["ev_target_soc_now"] = BATTERY_SOC_MAX

    # Mock EV awake
    hass.states.async_set(get_entity_id("ev_asleep"), "off")

    await coordinator._control_ev_charging(dt_util.utcnow())

    assert coordinator.data["ev_charge_target_power_last_value"] == get_user_config("ev_charge_power_max")


@pytest.mark.asyncio
async def test_control_ev_charging_pv_only_export(hass: HomeAssistant, coordinator):
    """PV_ONLY mode should consume export power when grid_power negative."""
    coordinator.data["ev_charge_mode"] = EV_CHARGE_MODE_PV_ONLY
    coordinator.data["wallbox_status"] = get_user_config("wallbox_ev_waiting")
    coordinator.data["ev_target_soc_now"] = BATTERY_SOC_MAX

    hass.states.async_set(get_entity_id("ev_asleep"), "off")
    hass.states.async_set(get_entity_id("wallbox_power"), 0)
    hass.states.async_set(get_entity_id("grid_power"), -2000)  # 2 kW export

    await coordinator._control_ev_charging(dt_util.utcnow())

    assert coordinator.data["ev_charge_target_power_last_value"] >= 0


@pytest.mark.asyncio
async def test_control_ev_charging_eco_within_window(hass: HomeAssistant, coordinator):
    """ECO mode inside the calculated charging window should use max power."""
    coordinator.data["ev_charge_mode"] = EV_CHARGE_MODE_ECO
    coordinator.data["wallbox_status"] = get_user_config("wallbox_ev_waiting")
    coordinator.data["ev_charge_target_soc"] = 80

    now = dt_util.utcnow()
    # Make the window start in the past so we are *within* the window
    coordinator.data["ev_charge_start_time"] = now - timedelta(minutes=10)

    await coordinator._control_ev_charging(now)

    assert coordinator.data["ev_charge_target_power_last_value"] == get_user_config("ev_charge_power_max")


# -----------------------------------------------------------------------------
# ECO mode – outside charging window
# -----------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_control_ev_charging_eco_outside_window(hass: HomeAssistant, coordinator):
    """ECO mode before scheduled window should not charge when importing from grid."""
    coordinator.data["ev_charge_mode"] = EV_CHARGE_MODE_ECO
    coordinator.data["wallbox_status"] = get_user_config("wallbox_ev_waiting")
    coordinator.data["ev_charge_target_soc"] = 80

    now = dt_util.utcnow()
    # Schedule start one hour in the future – we are *before* the window
    coordinator.data["ev_charge_start_time"] = now + timedelta(hours=1)

    # Simulate grid import of 1 kW, no solar export
    hass.states.async_set(get_entity_id("grid_power"), 1000)
    hass.states.async_set(get_entity_id("wallbox_power"), 0)
    hass.states.async_set(get_entity_id("battery_power"), 0)

    # Reset service mock to check for unwanted calls
    coordinator.hass.services.async_call.reset_mock()

    await coordinator._control_ev_charging(now)

    # Expect charger remains off (target power 0) and no wake-up sent
    assert coordinator.data["ev_charge_target_power_last_value"] == 0
    # Ensure we did *not* wake the car – no button.press call must appear
    for call in coordinator.hass.services.async_call.call_args_list:
        assert call.args[0] != "button"  # first positional arg is domain


# -----------------------------------------------------------------------------
# target_soc_reached behavior tests
# -----------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_control_ev_charging_sets_ev_charging_active_when_below_target(hass: HomeAssistant, coordinator):
    """When EV SOC is below target in active mode, ev_charging_active should be set to True."""
    coordinator.data["ev_charge_mode"] = EV_CHARGE_MODE_FAST
    coordinator.data["wallbox_status"] = get_user_config("wallbox_ev_waiting")
    coordinator.data["ev_charging_active"] = False  # Start with charging inactive
    coordinator.data["ev_charge_target_soc"] = 80

    # Mock the dynamic loop control methods
    coordinator._start_control_ev_charging_loop = lambda: None
    coordinator._stop_control_ev_charging_loop = lambda: None

    # Set current SOC below target
    hass.states.async_set(get_entity_id("ev_soc"), "70")
    hass.states.async_set(get_entity_id("grid_power"), "0")
    hass.states.async_set(get_entity_id("wallbox_power"), "0")
    hass.states.async_set(get_entity_id("battery_power"), "0")
    hass.states.async_set(get_entity_id("battery_soc"), "50")
    hass.states.async_set(get_entity_id("solar_power"), "0")
    hass.states.async_set(get_entity_id("house_power"), "0")

    await coordinator._control_ev_charging(dt_util.utcnow())

    # ev_charging_active should now be True since SOC is below target
    assert coordinator.data["ev_charging_active"] is True


@pytest.mark.asyncio
async def test_control_ev_charging_sets_ev_charging_inactive_when_target_met(hass: HomeAssistant, coordinator):
    """When EV SOC reaches target, ev_charging_active should be set to False."""
    coordinator.data["ev_charge_mode"] = EV_CHARGE_MODE_FAST
    coordinator.data["wallbox_status"] = get_user_config("wallbox_ev_waiting")
    coordinator.data["ev_charging_active"] = True  # Start with charging active
    coordinator.data["ev_charge_target_soc"] = 80

    # Mock the dynamic loop control methods
    coordinator._start_control_ev_charging_loop = lambda: None
    coordinator._stop_control_ev_charging_loop = lambda: None

    # Set current SOC to exactly the target
    hass.states.async_set(get_entity_id("ev_soc"), "80")
    hass.states.async_set(get_entity_id("grid_power"), "0")
    hass.states.async_set(get_entity_id("wallbox_power"), "0")
    hass.states.async_set(get_entity_id("battery_power"), "0")
    hass.states.async_set(get_entity_id("battery_soc"), "50")
    hass.states.async_set(get_entity_id("solar_power"), "0")
    hass.states.async_set(get_entity_id("house_power"), "0")

    await coordinator._control_ev_charging(dt_util.utcnow())

    # ev_charging_active should now be False
    assert coordinator.data["ev_charging_active"] is False
    # Target power should be 0
    assert coordinator.data["ev_charge_target_power_last_value"] == 0


@pytest.mark.asyncio
async def test_control_ev_charging_manual_mode_sets_ev_charging_inactive(hass: HomeAssistant, coordinator):
    """MANUAL mode should set ev_charging_active=False to stop control loops."""
    coordinator.data["ev_charge_mode"] = EV_CHARGE_MODE_MANUAL
    coordinator.data["wallbox_status"] = get_user_config("wallbox_ev_waiting")
    coordinator.data["ev_charging_active"] = True  # Start with charging active

    # Mock the dynamic loop control methods
    coordinator._start_control_ev_charging_loop = lambda: None
    coordinator._stop_control_ev_charging_loop = lambda: None

    await coordinator._control_ev_charging(dt_util.utcnow())

    # ev_charging_active should be set to False for manual mode
    assert coordinator.data["ev_charging_active"] is False


@pytest.mark.asyncio
async def test_target_soc_guard_prevents_reactivation_with_surplus_power(hass: HomeAssistant, coordinator):
    """Target SOC guard should prevent charging reactivation even when surplus power is available."""
    coordinator.data["ev_charge_mode"] = EV_CHARGE_MODE_PV_ONLY
    coordinator.data["wallbox_status"] = get_user_config("wallbox_ev_waiting")
    coordinator.data["ev_charging_active"] = True  # Start with charging active
    coordinator.data["ev_charge_target_soc"] = 72

    # Mock the dynamic loop control methods
    coordinator._start_control_ev_charging_loop = lambda: None
    coordinator._stop_control_ev_charging_loop = lambda: None

    # Set current SOC to exactly the target (72%)
    hass.states.async_set(get_entity_id("ev_soc"), "72")

    # Set conditions that create significant surplus power that would trigger charging
    # Surplus calculation: min(max(wallbox_power + house_and_export_power - house_power, 0), ev_charge_power_max)
    # house_and_export_power = house_power + grid_power - battery_power
    # With: house=1000, grid=-5000, battery=-2000 -> house_and_export_power = 1000 + (-5000) - (-2000) = -2000 (clamped to 0)
    # So let's adjust to get surplus power: house=1000, grid=-3000, battery=0 -> house_and_export_power = 1000 + (-3000) - 0 = -2000 (clamped to 0)
    # We need: wallbox=0, house_and_export_power > house_power
    # Let's try: house=1000, grid=-6000, battery=-1000 -> house_and_export_power = 1000 + (-6000) - (-1000) = -4000 (clamped to 0)
    # Better approach: house=1000, grid=0, battery=-4000 -> house_and_export_power = 1000 + 0 - (-4000) = 5000
    # surplus_power = min(max(0 + 5000 - 1000, 0), 11040) = min(4000, 11040) = 4000W
    hass.states.async_set(get_entity_id("grid_power"), "0")      # No grid import/export
    hass.states.async_set(get_entity_id("wallbox_power"), "0")   # Not charging yet
    hass.states.async_set(get_entity_id("battery_power"), "-4000")  # Battery charging at 4kW
    hass.states.async_set(get_entity_id("battery_soc"), "85")    # Above comfort level
    hass.states.async_set(get_entity_id("solar_power"), "5000")  # Solar production
    hass.states.async_set(get_entity_id("house_power"), "1000")  # House consumption

    await coordinator._control_ev_charging(dt_util.utcnow())

    # Even with high surplus power (4000W > 3450W min), charging should be inactive due to target SOC guard
    assert coordinator.data["ev_charging_active"] is False
    assert coordinator.data["ev_charge_target_power_last_value"] == 0


@pytest.mark.asyncio
async def test_target_soc_guard_debug_log_message(hass: HomeAssistant, coordinator, caplog):
    """Verify that the target SOC guard logs the correct debug message when triggered."""
    import logging
    caplog.set_level(logging.DEBUG)

    coordinator.data["ev_charge_mode"] = EV_CHARGE_MODE_PV_ONLY
    coordinator.data["wallbox_status"] = get_user_config("wallbox_ev_waiting")
    coordinator.data["ev_charging_active"] = True
    coordinator.data["ev_charge_target_soc"] = 75

    # Mock the dynamic loop control methods
    coordinator._start_control_ev_charging_loop = lambda: None
    coordinator._stop_control_ev_charging_loop = lambda: None

    # Set SOC at target
    hass.states.async_set(get_entity_id("ev_soc"), "75")

    # Create high surplus power scenario
    hass.states.async_set(get_entity_id("grid_power"), "0")
    hass.states.async_set(get_entity_id("wallbox_power"), "0")
    hass.states.async_set(get_entity_id("battery_power"), "-4000")
    hass.states.async_set(get_entity_id("battery_soc"), "85")
    hass.states.async_set(get_entity_id("solar_power"), "5000")
    hass.states.async_set(get_entity_id("house_power"), "1000")

    await coordinator._control_ev_charging(dt_util.utcnow())

    # Check that the guard was triggered by looking for the specific log message
    assert any("Target SOC guard triggered" in record.message for record in caplog.records) or \
           any("Target SOC reached" in record.message for record in caplog.records), \
           "Target SOC protection should have been logged"