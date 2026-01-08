"""Time platform for AIO-EMS."""
from datetime import time
import logging

# Home Assistant 2022.11 introduced the `time` platform (TimeEntity).  For
# unit-tests or very old cores we fall back to a dummy Entity base so the
# module can still be imported.

try:
    from homeassistant.components.time import TimeEntity  # type: ignore
except ImportError:  # pragma: no cover – backward-compat for test envs
    from homeassistant.helpers.entity import Entity as TimeEntity  # type: ignore

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.entity import DeviceInfo

from .const import (
    DOMAIN,
    NAME,
    EV_CHARGE_ECO_TOD_DEFAULT,
    EV_CHARGE_ECO_TOD_ENTITY_ID,
    ICON_EV_CHARGE_ECO_TOD,
)
from .entity import AioEmsEntity
from .coordinator import AIOEMSCoordinator

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up AIO-EMS time entities."""
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([
        EVChargeEcoTimeOfDay(coordinator, entry),
    ])


class EVChargeEcoTimeOfDay(AioEmsEntity, TimeEntity):
    """Time entity for setting the ECO charge target time of day."""

    def __init__(self, coordinator, entry):
        """Initialize the time entity."""
        super().__init__(coordinator, entry)
        self._attr_has_entity_name = True
        self._attr_translation_key = "ev_target_next_morning_tod"
        self._attr_unique_id = EV_CHARGE_ECO_TOD_ENTITY_ID.split(".", 1)[1]
        self._attr_icon = ICON_EV_CHARGE_ECO_TOD
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=NAME,
            manufacturer=NAME,
            model="EMS Controller",
        )

        # Ensure the entity has the correct entity_id with aio_ems_ prefix
        self.entity_id = EV_CHARGE_ECO_TOD_ENTITY_ID

    @property
    def native_value(self) -> time:
        """Return the current time value."""
        tod_str = self.coordinator.data.get("ev_charge_eco_tod", EV_CHARGE_ECO_TOD_DEFAULT)
        try:
            # Parse HH:MM format to time object
            hour, minute = map(int, tod_str.split(':'))
            return time(hour=hour, minute=minute)
        except (ValueError, AttributeError):
            # Return default time if there's an error
            hour, minute = map(int, EV_CHARGE_ECO_TOD_DEFAULT.split(':'))
            return time(hour=hour, minute=minute)

    async def async_set_value(self, value: time) -> None:
        """Update the time value."""
        # Format as HH:MM string
        time_str = f"{value.hour:02d}:{value.minute:02d}"
        self.coordinator.data["ev_charge_eco_tod"] = time_str

        # Schedule a recalculation immediately to reflect the new time
        await self.coordinator._async_recalculate_and_update(True)
        self.async_write_ha_state()