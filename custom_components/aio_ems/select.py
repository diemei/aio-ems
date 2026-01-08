"""Select entities for AIO-EMS."""
from __future__ import annotations

import logging
from typing import Any, Optional

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import (
    DOMAIN,
    NAME,
    EV_CHARGE_MODES,
    BATTERY_MODES,
    EV_CHARGE_MODE_ENTITY_ID,
    BATTERY_MODE_ENTITY_ID,
)
from .coordinator import AIOEMSCoordinator

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities
) -> None:
    """Set up select entities."""
    coordinator: AIOEMSCoordinator = hass.data[DOMAIN][entry.entry_id]

    entities = [
        EvChargeModeSelect(coordinator, entry),
        BatteryModeSelect(coordinator, entry),
    ]

    async_add_entities(entities)


def _get_unique_id(entity_id: str) -> str:
    """Get unique ID for an entity ID."""
    return entity_id.split(".")[-1]


class EvChargeModeSelect(CoordinatorEntity, SelectEntity):
    """Representation of the EV charge mode select entity."""

    def __init__(self, coordinator: AIOEMSCoordinator, entry: ConfigEntry) -> None:
        """Initialize the select entity."""
        super().__init__(coordinator)
        self._attr_has_entity_name = True
        self._attr_translation_key = "ev_charge_mode"
        self._attr_unique_id = _get_unique_id(EV_CHARGE_MODE_ENTITY_ID)
        self._attr_icon = "mdi:car-electric"
        self._attr_options = EV_CHARGE_MODES
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=NAME,
            manufacturer=NAME,
            model="EMS Controller",
        )
        self.entity_id = EV_CHARGE_MODE_ENTITY_ID

    @property
    def current_option(self) -> Optional[str]:
        """Return the current selected option."""
        return self.coordinator.data.get("ev_charge_mode")

    async def async_select_option(self, option: str) -> None:
        """Change the selected option."""
        if option not in self._attr_options:
            return
        self.coordinator.data["ev_charge_mode"] = option
        self.async_write_ha_state()


class BatteryModeSelect(CoordinatorEntity, SelectEntity):
    """Representation of the battery mode select entity."""

    def __init__(self, coordinator: AIOEMSCoordinator, entry: ConfigEntry) -> None:
        """Initialize the select entity."""
        super().__init__(coordinator)
        self._attr_has_entity_name = True
        self._attr_translation_key = "battery_mode"
        self._attr_unique_id = _get_unique_id(BATTERY_MODE_ENTITY_ID)
        self._attr_icon = "mdi:battery"
        self._attr_options = BATTERY_MODES
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=NAME,
            manufacturer=NAME,
            model="EMS Controller",
        )
        self.entity_id = BATTERY_MODE_ENTITY_ID

    @property
    def current_option(self) -> Optional[str]:
        """Return the current selected option."""
        return self.coordinator.data.get("battery_mode")

    async def async_select_option(self, option: str) -> None:
        """Change the selected option."""
        if option not in self._attr_options:
            return
        self.coordinator.data["battery_mode"] = option
        self.async_write_ha_state()