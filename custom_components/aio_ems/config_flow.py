"""Config and options flow for AIO-EMS.

Note: No user-facing options are exposed yet. Entity IDs and power limits must
still be adjusted manually in `custom_components/aio_ems/config.py` and
`const.py` after installing the integration.
"""
from homeassistant import config_entries

from .const import DOMAIN


class AioEmsFlowHandler(config_entries.ConfigFlow, domain=DOMAIN):
    """Config flow for AIO-EMS (no initial fields required)."""

    VERSION = 1

    async def async_step_user(self, user_input=None):
        """Create the entry immediately – no credentials needed."""
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")

        return self.async_create_entry(title="AIO-EMS", data={})
