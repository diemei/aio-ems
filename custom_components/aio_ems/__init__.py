"""
Custom integration to integrate AIO‑EMS with Home Assistant.

For more details about this integration, please refer to
https://github.com/diemei/aio-ems
"""
import logging
from datetime import timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import (
    DOMAIN,
    PLATFORMS,
    STARTUP_MESSAGE,
)
from .coordinator import AIOEMSCoordinator
from .config import ENTITY_MAPPINGS, get_entity_id  # local import to avoid cycles

SCAN_INTERVAL = timedelta(seconds=30)

_LOGGER: logging.Logger = logging.getLogger(__package__)


async def async_setup(hass: HomeAssistant, config: dict):
    """Set up this integration using YAML is not supported."""
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up AIO-EMS from a config entry."""
    _LOGGER.info(STARTUP_MESSAGE)

    # ------------------------------------------------------------------
    # Sanity-check: ensure all entities referenced in ENTITY_MAPPINGS exist
    # ------------------------------------------------------------------
    missing_entities = []
    for key in ENTITY_MAPPINGS:
        entity_id = get_entity_id(key)
        if hass.states.get(entity_id) is None:
            missing_entities.append(entity_id)

    if missing_entities:
        _LOGGER.error(
            "AIO-EMS startup aborted – the following required entity IDs are missing: %s",
            ", ".join(missing_entities),
        )
        # Abort setup so the user can fix the missing sensors first
        return False

    # Lazy import here to avoid circular dependency during startup
    from .coordinator import AIOEMSCoordinator

    # Pure local mode – coordinator does not need an API client anymore
    coordinator = AIOEMSCoordinator(hass)

    # Start coordinator
    await coordinator.async_config_entry_first_refresh()

    # Store coordinator in hass.data
    if DOMAIN not in hass.data:
        hass.data[DOMAIN] = {}
    hass.data[DOMAIN][entry.entry_id] = coordinator

    # Load platforms
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        hass.data[DOMAIN].pop(entry.entry_id)

    return unload_ok


async def async_reload_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload config entry."""
    await async_unload_entry(hass, entry)
    await async_setup_entry(hass, entry)
