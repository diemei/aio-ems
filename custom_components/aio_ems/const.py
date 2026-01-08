"""Constants for the AIO-EMS integration."""
from homeassistant.const import Platform

# Base component constants
NAME = "AIO-EMS"
DOMAIN = "aio_ems"
DOMAIN_DATA = f"{DOMAIN}_data"
VERSION = "0.1.1"

ATTRIBUTION = "Data provided by AIO-EMS"
ISSUE_URL = "https://github.com/diemei/aio-ems/issues"

# Icons
ICON = "mdi:format-quote-close"
ICON_EV_CHARGE_MODE = "mdi:ev-station"
ICON_BATTERY_MODE = "mdi:home-battery"
ICON_EV_TARGET_SOC = "mdi:battery-charging-100"
ICON_EV_CHARGE_ECO_TOD = "mdi:clock-time-eight-outline"

# Platforms (TIME is available only in HA >= 2022.11)
try:
    TIME_PLATFORM = Platform.TIME  # type: ignore[attr-defined]
except AttributeError:  # pre-2022.11
    TIME_PLATFORM = "time"  # fallback string for unit-test stubs

PLATFORMS = [
    Platform.SELECT,
    Platform.SENSOR,
    Platform.NUMBER,
    TIME_PLATFORM,
]

# Configuration and options
CONF_ENABLED = "enabled"

# Configuration keys for config flow
CONF_WALLBOX_EV_DISCONNECTED = "wallbox_ev_disconnected"
CONF_WALLBOX_EV_WAITING = "wallbox_ev_waiting"
CONF_WALLBOX_EV_CHARGING = "wallbox_ev_charging"
CONF_EV_CHARGE_POWER_MIN = "ev_charge_power_min"
CONF_EV_CHARGE_POWER_MAX = "ev_charge_power_max"
CONF_EV_KWH_PER_SOC_PERCENT = "ev_kwh_per_soc_percent"
CONF_PV_CONVERTER_POWER_MAX = "pv_converter_power_max"
CONF_BATTERY_CAPACITY = "battery_capacity"
CONF_BATTERY_SOC_MIN = "battery_soc_min"
CONF_BATTERY_SOC_MAX = "battery_soc_max"
CONF_EV_CHARGE_POWER_STEP = "ev_charge_power_step"
CONF_EV_CHARGE_ECO_TOD = "ev_charge_eco_tod"
CONF_BATTERY_SOC_COMFORT_L = "battery_soc_comfort_l"
CONF_BATTERY_SOC_COMFORT_H = "battery_soc_comfort_h"

# Entity IDs
EV_CHARGE_MODE_ENTITY_ID = "select.aio_ems_ev_charge_mode"
BATTERY_MODE_ENTITY_ID = "select.aio_ems_battery_mode"
EV_TARGET_SOC_ENTITY_ID = "number.aio_ems_ev_target_soc"
EV_TARGET_NEXT_MORNING_SOC_ENTITY_ID = "number.aio_ems_ev_target_next_morning_soc"
EV_CHARGE_ECO_TOD_ENTITY_ID = "time.aio_ems_ev_target_next_morning_tod"

# EV Charge Mode values
EV_CHARGE_MODE_MANUAL = "manual"
EV_CHARGE_MODE_FAST = "fast"
EV_CHARGE_MODE_PV_ONLY = "pv_only"
EV_CHARGE_MODE_ECO = "eco"

# Battery Mode values
BATTERY_MODE_STANDARD = "standard"
BATTERY_MODE_ECONOMIC = "economic"
BATTERY_MODE_GRID_SUPPORT = "grid_support"

# Mode options (keys only, translations handle display names)
EV_CHARGE_MODES = [
    EV_CHARGE_MODE_MANUAL,
    EV_CHARGE_MODE_FAST,
    EV_CHARGE_MODE_PV_ONLY,
    EV_CHARGE_MODE_ECO,
]

BATTERY_MODES = [
    BATTERY_MODE_STANDARD,
    BATTERY_MODE_ECONOMIC,
    BATTERY_MODE_GRID_SUPPORT,
]

# Default configuration values
USER_CONF = {
    # EV / Wallbox
    CONF_WALLBOX_EV_DISCONNECTED: "EV Disconnected",
    CONF_WALLBOX_EV_WAITING: "Waiting for EV",
    CONF_WALLBOX_EV_CHARGING: "Charging",
    CONF_EV_CHARGE_POWER_MIN: 3450,  # W (5A * 3P * 230V)
    CONF_EV_CHARGE_POWER_MAX: 11040,  # W (16A * 3P * 230V)
    CONF_EV_KWH_PER_SOC_PERCENT: 65 / 100.0,  # kWh per 1% SOC
    CONF_PV_CONVERTER_POWER_MAX: 11000,  # W
    CONF_EV_CHARGE_POWER_STEP: 742,  # W (1A * 3P * 230V = 742W)

    # Battery
    CONF_BATTERY_CAPACITY: 7.0,  # kWh
    CONF_BATTERY_SOC_MIN: 10,  # %
    CONF_BATTERY_SOC_MAX: 100,  # %
    CONF_BATTERY_SOC_COMFORT_L: 80,  # % level below which we do not charge (lower bound of hytheresis)
    CONF_BATTERY_SOC_COMFORT_H: 90,  # % level below which we start charging (upper bound of hytheresis)
}

# EV / Wallbox constants
EV_CHARGE_VOLT_ALL_PHASES = 240 * 3  # V (3-phase equivalent for power ↔ amps conversion)
EV_TARGET_SOC_DEFAULT: int = 80  # %
EV_TARGET_NEXT_MORNING_SOC_DEFAULT: int = 40  # %
EV_CHARGE_ECO_START_TIME_TOD = "20:00"
EV_CHARGE_ECO_TOD_DEFAULT = "07:00"
EV_SWITCH_OFF_CHARGER_AFTER_POWER_0_MINUTES = 2
EV_SWITCH_OFF_BT_CONNECTION_AFTER_CHARGER_OFF_MINUTES = 5

# Battery SOC hard limits
BATTERY_SOC_MIN = 10   # %
BATTERY_SOC_MAX = 100  # %

# Update frequencies
FORECAST_FREQUENCY = 3600  # 1 hour
CONTROL_FREQUENCY = 60  # 60 seconds

# Defaults
DEFAULT_NAME = DOMAIN

STARTUP_MESSAGE = f"""
-------------------------------------------------------------------
{NAME}
Version: {VERSION}
This is a custom integration!
If you have any issues with this you need to open an issue here:
{ISSUE_URL}
-------------------------------------------------------------------
"""
