"""The sensor platform for AIO-EMS."""
# Sensor platform placeholder.
# Currently no sensors are exposed by the integration, but the file remains so
# Home Assistant can import the platform without errors.  Future versions may
# add EMS metrics here.

# pylint: disable=unused-argument

from datetime import datetime  # noqa: F401 – placeholder import for potential future use
from homeassistant.components.sensor import SensorEntity  # noqa: F401
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.util import dt as dt_util

# Currently we don't create any sensor entities.

# No coordinator import needed for now.


def _get_unique_id(entity_id: str) -> str:
    """Get the unique ID from a full entity ID."""
    # Extract the unique ID part after the platform prefix
    return entity_id.split(".", 1)[1]


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the AIO-EMS sensor entities."""
    # No sensors to add at this time.
    async_add_entities([])

# -----------------------------------------------------------------------------
# Previous timestamp sensor implementation has been removed. If you need those
# values again simply re-introduce the classes below and add them in
# async_setup_entry.
# -----------------------------------------------------------------------------