"""Number platform for AIO-EMS."""
from homeassistant.components.number import NumberEntity, NumberDeviceClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.const import PERCENTAGE
from homeassistant.helpers.typing import ConfigType, DiscoveryInfoType
from homeassistant.helpers.entity import DeviceInfo
from typing import Optional

from .const import (
    DOMAIN,
    EV_TARGET_SOC_ENTITY_ID,
    ICON_EV_TARGET_SOC,
    BATTERY_SOC_MIN,
    BATTERY_SOC_MAX,
    NAME,
    EV_TARGET_NEXT_MORNING_SOC_ENTITY_ID,
)
from .entity import AioEmsEntity
from .coordinator import AIOEMSCoordinator


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up the AIO-EMS number entities."""
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([
        EVTargetSOCNumber(coordinator, entry),
        NextMorningTargetNumber(coordinator, entry),
    ])


class EVTargetSOCNumber(AioEmsEntity, NumberEntity):
    """EV Target SOC Number Entity."""

    def __init__(self, coordinator, entry):
        """Initialize the number entity."""
        super().__init__(coordinator, entry)
        self._attr_has_entity_name = True
        self._attr_translation_key = "ev_target_soc"
        self._attr_unique_id = EV_TARGET_SOC_ENTITY_ID.split(".", 1)[1]
        self._attr_native_min_value = BATTERY_SOC_MIN
        self._attr_native_max_value = BATTERY_SOC_MAX
        self._attr_native_step = 1
        self._attr_native_unit_of_measurement = PERCENTAGE
        self._attr_icon = ICON_EV_TARGET_SOC
        self._attr_device_class = NumberDeviceClass.BATTERY
        self._attr_should_poll = False
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=NAME,
            manufacturer=NAME,
            model="EMS Controller",
        )

        # Ensure the entity has the correct entity_id with aio_ems_ prefix
        self.entity_id = EV_TARGET_SOC_ENTITY_ID

    @property
    def native_value(self) -> float:
        """Return the current value."""
        return self.coordinator.data.get("ev_charge_target_soc", 80)

    async def async_set_native_value(self, value: float) -> None:
        """Update the current value."""
        if not BATTERY_SOC_MIN <= value <= BATTERY_SOC_MAX:
            raise ValueError(f"Value must be between {BATTERY_SOC_MIN} and {BATTERY_SOC_MAX}")
        # Update coordinator state directly (local-only architecture)
        self.coordinator.data["ev_charge_target_soc"] = int(value)
        await self.coordinator._async_recalculate_and_update()


class NextMorningTargetNumber(AioEmsEntity, NumberEntity):
    """EV Target SOC that should be reached by the next morning when in ECO."""

    def __init__(self, coordinator, entry):
        super().__init__(coordinator, entry)
        self._attr_has_entity_name = True
        self._attr_translation_key = "ev_target_next_morning_soc"
        self._attr_unique_id = EV_TARGET_NEXT_MORNING_SOC_ENTITY_ID.split(".", 1)[1]
        self._attr_native_min_value = BATTERY_SOC_MIN
        self._attr_native_max_value = BATTERY_SOC_MAX
        self._attr_native_step = 1
        self._attr_native_unit_of_measurement = PERCENTAGE
        self._attr_icon = ICON_EV_TARGET_SOC
        self._attr_device_class = NumberDeviceClass.BATTERY
        self._attr_should_poll = False
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=NAME,
            manufacturer=NAME,
            model="EMS Controller",
        )

        self.entity_id = EV_TARGET_NEXT_MORNING_SOC_ENTITY_ID

    @property
    def native_value(self) -> float:
        return self.coordinator.data.get("ev_target_next_morning_soc", 60)

    async def async_set_native_value(self, value: float) -> None:
        if not BATTERY_SOC_MIN <= value <= BATTERY_SOC_MAX:
            raise ValueError
        self.coordinator.data["ev_target_next_morning_soc"] = int(value)
        self.async_write_ha_state()


async def async_setup_platform(
    hass: HomeAssistant,
    config: ConfigType,
    async_add_entities: AddEntitiesCallback,
    discovery_info: Optional[DiscoveryInfoType] = None,
) -> None:
    """Set up the number platform."""
    # This function is not used as we use async_setup_entry
    pass