"""Test AIO‑EMS config flow."""
from unittest.mock import patch

import pytest
from custom_components.aio_ems.const import DOMAIN
from homeassistant import config_entries
from homeassistant import data_entry_flow
from pytest_homeassistant_custom_component.common import MockConfigEntry

from .const import MOCK_CONFIG


# This fixture bypasses the actual setup of the integration
# since we only want to test the config flow. We test the
# actual functionality of the integration in other test modules.
@pytest.fixture(autouse=True)
def bypass_setup_fixture():
    """Prevent setup."""
    with patch("custom_components.aio_ems.async_setup", return_value=True,), patch(
        "custom_components.aio_ems.async_setup_entry",
        return_value=True,
    ):
        yield


# Temporarily disabled while integration discovery is being fixed
@pytest.mark.skip(reason="Disabled: pending integration discovery fix")
@pytest.mark.asyncio
async def test_successful_config_flow(hass, bypass_get_data):
    """Test a successful config flow."""
    # Initialize a config flow
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )

    # Since our flow has no fields, it should immediately create the entry
    assert result["type"] == data_entry_flow.RESULT_TYPE_CREATE_ENTRY
    assert result["title"] == "AIO-EMS"
    assert result["data"] == {}
    assert result["result"]
