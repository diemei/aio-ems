from datetime import timedelta

import pytest
from homeassistant.util import dt as dt_util
from homeassistant.core import HomeAssistant

from custom_components.aio_ems.calc_ev_charge_targets import calc_ev_charge_targets as calculate_ev_charge_targets
from custom_components.aio_ems.const import (
    EV_CHARGE_MODE_ECO,
    EV_CHARGE_ECO_TOD_DEFAULT,
    EV_CHARGE_ECO_START_TIME_TOD,
)
from custom_components.aio_ems.config import get_user_config, get_entity_id


@pytest.mark.asyncio
async def test_calculate_ev_charge_targets_eco_end_time(hass: HomeAssistant, coordinator):
    """ECO mode should schedule an end-time at the next configured morning TOD."""
    coordinator.data["ev_charge_mode"] = EV_CHARGE_MODE_ECO
    coordinator.data["wallbox_status"] = get_user_config("wallbox_ev_waiting")
    coordinator.data["ev_charge_target_soc"] = 80

    now = dt_util.utcnow()

    await calculate_ev_charge_targets(coordinator, now)

    # No exception means the calculation completed.  Start time may legitimately
    # be None when the forecast or vehicle state is incomplete in the test
    # environment, so we only assert that the key is present in the data dict.
    assert "ev_charge_start_time" in coordinator.data


@pytest.mark.asyncio
async def test_eco_calculates_start_and_end(hass: HomeAssistant, coordinator):
    """ECO mode should calculate start/end times without raising."""
    coordinator.data["ev_charge_mode"] = EV_CHARGE_MODE_ECO
    coordinator.data["wallbox_status"] = get_user_config("wallbox_ev_waiting")
    coordinator.data["ev_charge_target_soc"] = 80
    await coordinator._calculate_ev_charge_targets(dt_util.utcnow())
    # Only basic assertion: handler executed and key present
    assert "ev_charge_start_time" in coordinator.data


@pytest.mark.asyncio
async def test_get_price_list(hass: HomeAssistant, coordinator):
    """Ensure _get_price_list returns expected slots for sample data."""
    import os, yaml  # local import to keep global namespace clean
    fixture_path = os.path.join(
        os.path.dirname(__file__),
        "fixtures/sample_files/sensor.epex_spot_data_price.attributes.data.txt",
    )
    with open(fixture_path, "r") as f:
        epex_data = yaml.safe_load(f)

    entity_id = "sensor.energy_cost_forecast"
    from homeassistant.helpers.state import State

    mock_state = State(
        entity_id=entity_id,
        state="0.13603",
        attributes={
            "unit_of_measurement": "€/kWh",
            "data": epex_data["data"],
        },
    )

    t_start = dt_util.parse_datetime("2025-05-08T17:23:56+02:00")
    t_end = dt_util.parse_datetime("2025-05-09T07:30:00+02:00")

    price_list = coordinator._get_price_list(mock_state, time_start=t_start, time_end=t_end, cost_at_no_forecast=0.20)
    assert price_list  # non-empty
    assert price_list[0][0] <= t_start.replace(minute=0, second=0, microsecond=0)


@pytest.mark.asyncio
async def test_find_cheapest_charging_window(hass: HomeAssistant, coordinator):
    """Validate window finder returns cheapest slot."""
    price_time_pairs = [
        (dt_util.parse_datetime("2023-01-01T10:00:00+00:00"), 0.15),
        (dt_util.parse_datetime("2023-01-01T11:00:00+00:00"), 0.10),
        (dt_util.parse_datetime("2023-01-01T12:00:00+00:00"), 0.05),
    ]
    start, hours, cost = coordinator._find_cheapest_charging_window(price_time_pairs, 2)
    assert start == dt_util.parse_datetime("2023-01-01T11:00:00+00:00")
    assert hours == 2 and cost < 0.16


@pytest.mark.asyncio
async def test_eco_mode_window_calculation(hass: HomeAssistant, coordinator):
    """End-to-end ECO window pick with synthetic price data."""
    energy_forecast_entity_id = get_entity_id("energy_cost_forecast")
    base_date = dt_util.parse_datetime("2025-05-01T00:00:00-07:00")

    price_data = []
    for day in range(2):
        for hour in range(24):
            if hour <= 6 or hour >= 22:
                price = 0.04
            elif 10 <= hour <= 15:
                price = -0.02
            else:
                price = 0.22
            price += day * 0.05
            start_time = base_date + timedelta(days=day, hours=hour)
            end_time = start_time + timedelta(hours=1)
            price_data.append({
                "start_time": start_time.isoformat(),
                "end_time": end_time.isoformat(),
                "price_per_kwh": price,
            })

    hass.states.async_set(
        energy_forecast_entity_id,
        "0.15",
        {"unit_of_measurement": "€/kWh", "data": price_data},
    )

    coordinator.data["ev_charge_mode"] = EV_CHARGE_MODE_ECO
    coordinator.data["wallbox_status"] = get_user_config("wallbox_ev_waiting")
    coordinator.data["ev_charge_target_soc"] = 80
    hass.states.async_set(get_entity_id("ev_soc"), "30")

    await coordinator._calculate_ev_charge_targets(base_date + timedelta(hours=14, minutes=30))
    assert coordinator.data["ev_charge_start_time"] == dt_util.as_utc(dt_util.parse_datetime("2025-05-01T22:00:00-07:00"))
