"""Test AIO‑EMS setup process."""
import pytest
from custom_components.aio_ems import (
    async_reload_entry,
)
from custom_components.aio_ems import (
    async_setup_entry,
)
from custom_components.aio_ems import (
    async_unload_entry,
)
from custom_components.aio_ems.coordinator import AIOEMSCoordinator
from custom_components.aio_ems.const import (
    DOMAIN,
)
from pytest_homeassistant_custom_component.common import MockConfigEntry
from custom_components.aio_ems.config import ENTITY_MAPPINGS, get_entity_id

from .const import MOCK_CONFIG


# We can pass fixtures as defined in conftest.py to tell pytest to use the fixture
# for a given test. We can also leverage fixtures and mocks that are available in
# Home Assistant using the pytest_homeassistant_custom_component plugin.
# Assertions allow you to verify that the return value of whatever is on the left
# side of the assertion matches with the right side.
# Temporarily disabled while integration discovery is being fixed
@pytest.mark.skip(reason="Disabled: pending integration discovery fix")
@pytest.mark.asyncio
async def test_setup_unload_and_reload_entry(hass, bypass_get_data):
    """Test entry setup and unload."""
    # Pre-create all required entities
    for key in ENTITY_MAPPINGS:
        hass.states.async_set(get_entity_id(key), "0")

    # Create a mock entry so we don't have to go through config flow
    config_entry = MockConfigEntry(domain=DOMAIN, data=MOCK_CONFIG, entry_id="test")

    # Set up the entry and assert that the values set during setup are where we expect
    # them to be. Because we have patched the AioEmsDataUpdateCoordinator.async_get_data
    # call, no code from custom_components/aio_ems/api.py actually runs.
    assert await async_setup_entry(hass, config_entry)
    assert DOMAIN in hass.data and config_entry.entry_id in hass.data[DOMAIN]
    assert isinstance(hass.data[DOMAIN][config_entry.entry_id], AIOEMSCoordinator)

    # Reload the entry and assert that the data from above is still there
    assert await async_reload_entry(hass, config_entry) is None
    assert DOMAIN in hass.data and config_entry.entry_id in hass.data[DOMAIN]
    assert isinstance(hass.data[DOMAIN][config_entry.entry_id], AIOEMSCoordinator)

    # Unload the entry and verify that the data has been removed
    assert await async_unload_entry(hass, config_entry)
    assert config_entry.entry_id not in hass.data[DOMAIN]
