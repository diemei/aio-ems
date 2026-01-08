"""Configuration utilities for AIO-EMS."""
import logging
from typing import Any, Dict

from .const import USER_CONF

_LOGGER = logging.getLogger(__name__)

# Entity ID mappings with descriptions
ENTITY_MAPPINGS = {
    # PV
    "solar_power": "sensor.pv_power",  # Solar power in [W]. Positive value.

    # House Battery
    "battery_power": "sensor.battery_power",  # House battery power in [W]. Negative: charging, positive: discharging.
    "battery_soc": "sensor.battery_state_of_charge",  # House battery state of charge in [%]. Range: 0-100.

    # House
    "house_power": "sensor.house_consumption",  # House power consumption in [W]. Positive value.

    # Grid
    "grid_power": "sensor.active_power",  # Grid power in [W]. Positive: export to grid. Negative: import from grid.

    # EV & Wallbox
    "wallbox_status": "sensor.myenergi_zappi_20244923_plug_status",  # EV plugged in status. See config "wallbox_ev_...".
    "wallbox_power": "sensor.myenergi_zappi_20244923_power_ct_internal_load",  # Wallbox power in [W]. Positive value.
    "ev_soc": "sensor.tesla_model_y_battery",  # EV state of charge in [%]. Range: 0-100.
    "ev_asleep": "binary_sensor.tesla_model_y_asleep",  # Check if the EV is asleep using the Tesla Cloud API., "On" or "Off".
    "ev_wake_up": "button.tesla_model_y_wake_up",  # Wake up the EV using the Tesla Cloud API.,
    "ev_charge_amp": "number.tesla_ble_5b2f6c_charging_amps",  # EV charging current in [A].,
    "ev_bt_connection_switch": "switch.tesla_ble_5b2f6c_ble_connection",  # Switch to activate BT-LE connection to EV. "On" or "Off",
    "ev_charger_switch": "switch.tesla_ble_5b2f6c_charger_switch",  # Switch to activate/deactivate EV charger. "On" or "Off",

    # Weather Forecast
    "pv_forecast": "sensor.solcast_pv_forecast_forecast_today",  # Hourly weather forecast. Data in attributes.detailedHourly. See custom_components/aio_ems/sample_files/sensor.solcast_pv_forecast_forecast_today.attributes.detailedHourly.txt

    # Energy Cost Forecast
    "energy_cost_forecast": "sensor.epex_spot_data_total_price",  # Hourly energy cost forecast. Data in attributes.data. See custom_components/aio_ems/sample_files/sensor.epex_spot_data_price.attributes.data.txt
}


def get_entity_id(key: str) -> str:
    """Get the entity ID for a given key."""
    if key not in ENTITY_MAPPINGS:
        _LOGGER.warning("Entity mapping not found for key: %s", key)
        raise KeyError(f"Unknown entity key: {key}")
    return ENTITY_MAPPINGS[key]


def get_config_value(config: Dict[str, Any], key: str, default: Any = None) -> Any:
    """Get a configuration value with fallback to default config."""
    if config and key in config:
        return config[key]

    if key in USER_CONF:
        return USER_CONF[key]

    if default is not None:
        return default

    _LOGGER.warning("Configuration value not found for key: %s", key)
    raise KeyError(f"Unknown config key: {key}")


def validate_config(config: Dict[str, Any]) -> Dict[str, Any]:
    """Validate and merge user config with defaults."""
    validated_config = USER_CONF.copy()

    if config:
        # Only update with valid keys from user config
        for key, value in config.items():
            if key in USER_CONF:
                validated_config[key] = value
            else:
                _LOGGER.warning("Unknown config key ignored: %s", key)

    return validated_config


def get_user_config(key: str):
    """Backwards-compatibility wrapper – returns the configured value for *key*.

    This keeps existing imports in other modules and tests working even though
    we migrated to the simpler USER_CONF structure.
    """
    return get_config_value({}, key)  # empty dict -> fallback to defaults