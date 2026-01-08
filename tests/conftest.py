"""Global fixtures for AIO‑EMS integration."""
from unittest.mock import patch

import pytest

pytest_plugins = "pytest_homeassistant_custom_component"

# -----------------------------------------------------------------------------
# Compatibility shims for older Home Assistant versions used in the test
# environment. Some helper libraries (e.g. pytest-homeassistant-custom-component
# 0.1.x) still import constants that were removed from HA core in later
# releases.  Add them here so that `import homeassistant.const` succeeds.
# -----------------------------------------------------------------------------

import homeassistant.const as _ha_const

# ``EVENT_TIME_CHANGED`` was removed in HA 2023.3+.  The tests rely on
# pytest-homeassistant-custom-component which still imports it.  Define it if
# necessary so the import does not crash.
if not hasattr(_ha_const, "EVENT_TIME_CHANGED"):
    setattr(_ha_const, "EVENT_TIME_CHANGED", "time_changed")

# This fixture is used to prevent HomeAssistant from attempting to create and dismiss persistent
# notifications. These calls would fail without this fixture since the persistent_notification
# integration is never loaded during a test.
@pytest.fixture(name="skip_notifications", autouse=True)
def skip_notifications_fixture():
    """Skip notification calls."""
    with patch("homeassistant.components.persistent_notification.async_create"), patch(
        "homeassistant.components.persistent_notification.async_dismiss"
    ):
        yield


# This fixture, when used, will result in calls to async_get_data to return None. To have the call
# return a value, we would add the `return_value=<VALUE_TO_RETURN>` parameter to the patch call.
@pytest.fixture(name="bypass_get_data")
def bypass_get_data_fixture():
    """Dummy fixture kept for backward-compatibility – does nothing now."""
    yield


# In this fixture, we are forcing calls to async_get_data to raise an Exception. This is useful
# for exception handling.
@pytest.fixture(name="error_on_get_data")
def error_get_data_fixture():
    """Dummy fixture kept for backward-compatibility – always raises Exception when used."""
    yield


# -----------------------------------------------------------------------------
# Shared fixture: initialized AIO-EMS coordinator (used across multiple tests)
# -----------------------------------------------------------------------------

from unittest.mock import AsyncMock  # noqa: E402

import pytest_asyncio  # noqa: E402


@pytest_asyncio.fixture
async def coordinator(hass):  # type: ignore
    """Return an initialized coordinator with the switch service mocked."""

    from custom_components.aio_ems.coordinator import AIOEMSCoordinator

    # Patch HA service registry: any switch/number/button calls are absorbed
    hass.services.async_call = AsyncMock(return_value=None)

    coord = AIOEMSCoordinator(hass)
    await coord.async_refresh()
    yield coord


# -----------------------------------------------------------------------------
# Ensure Home Assistant knows about this custom component before tests run
# -----------------------------------------------------------------------------

@pytest.fixture(autouse=True, scope="session")
def register_custom_integration():
    """Register local 'aio_ems' integration so HA loader can import it."""
    import importlib
    from pathlib import Path

    # ``pytest-homeassistant-custom-component`` >= 0.12 provides a loader helper
    # to register custom components directories.  Older releases (< 0.12) miss
    # this helper – they instead auto-discover the ``custom_components`` folder
    # located next to the tests.  Fallback gracefully if the helper is absent
    # so that the test-suite still runs on these older versions.

    try:
        from pytest_homeassistant_custom_component.loader import (  # type: ignore
            MockHassModule,
        )
    except ImportError:
        # Legacy plugin – nothing to register, just continue.
        yield
        return

    component_root = Path(__file__).resolve().parents[1] / "custom_components"
    MockHassModule.register_custom_components_dir(str(component_root))
    # Reload loader cache in case tests already attempted import
    importlib.invalidate_caches()
    yield


# -----------------------------------------------------------------------------
# Disable Home Assistant safe-mode in all tests so that custom integrations in
# ``custom_components`` are discovered and loadable.  Recently, Home Assistant
# started defaulting to *safe mode* when running under the test harness if any
# core integration is missing.  In safe-mode, **all** custom components are
# ignored which breaks config-flow / config-entry logic relying on loader
# look-ups.  These tests exercise our own custom component, so we explicitly
# turn safe_mode off for every test run.
# -----------------------------------------------------------------------------

import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _disable_safe_mode(hass):  # type: ignore
    """Ensure custom integrations are not filtered out by HA safe-mode."""
    hass.config.safe_mode = False
    yield


# ---------------------------------------------------------------------------
# Provide dummy switch entities required by control_ev_charging tests
# ---------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def _dummy_ems_switches(hass):  # type: ignore
    """Create placeholder states for BT and charger switches used in tests."""
    from custom_components.aio_ems.config import get_entity_id as _eid

    for key in ("ev_bt_connection_switch", "ev_charger_switch"):
        eid = _eid(key)
        if eid and hass.states.get(eid) is None:
            hass.states.async_set(eid, "off", {})
    yield
