"""Set up VitaPower Diagnostics."""

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse

from .self_test import run_checks, test_dispatch_encoding

DOMAIN = "vitapower_diagnostics"


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Register a diagnostic action that uses only simulated readings."""

    async def self_test(call: ServiceCall) -> dict:
        return {**run_checks(), "gedeelde_modbus_code": await test_dispatch_encoding()}

    hass.services.async_register(
        DOMAIN, "test_laadmeting", self_test, supports_response=SupportsResponse.ONLY
    )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up the measurement sensor."""
    await hass.config_entries.async_forward_entry_setups(entry, [Platform.SENSOR])
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload the measurement sensor."""
    return await hass.config_entries.async_unload_platforms(entry, [Platform.SENSOR])
