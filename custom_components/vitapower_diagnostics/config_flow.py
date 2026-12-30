"""Configure the local VitaPower measurements."""

from homeassistant import config_entries


class VitaPowerDiagnosticsFlow(config_entries.ConfigFlow, domain="vitapower_diagnostics"):
    """Add one diagnostics instance."""

    VERSION = 1

    async def async_step_user(self, user_input=None):
        """Add the diagnostic sensors without credentials."""
        await self.async_set_unique_id("vitapower_diagnostics")
        self._abort_if_unique_id_configured()
        return self.async_create_entry(title="VitaPower Diagnostics", data={})
