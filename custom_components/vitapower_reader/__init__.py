"""AlphaESS VitaPower Reader integration."""

import asyncio

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError

from .const import DOMAIN
from .coordinator import VitaPowerCoordinator

PLATFORMS = [Platform.SENSOR]


async def async_setup(
    hass: HomeAssistant,
    config: dict,
) -> bool:
    """Set up the integration."""

    hass.data.setdefault(DOMAIN, {})

    async def send_command(power_w: int, duration_seconds: int) -> None:
        """Send a manually requested power through the Reader connection."""
        coordinator = next(iter(hass.data[DOMAIN].values()), None)
        if coordinator is None:
            raise HomeAssistantError("AlphaESS VitaPower Reader is not loaded.")

        if power_w and not hass.states.is_state("input_boolean.vitapower_automatisch", "off"):
            raise HomeAssistantError("Schakel automatisch aansturen eerst uit.")
        try:
            await coordinator.async_set_power(power_w, duration_seconds)
        except Exception as err:
            raise HomeAssistantError(f"AlphaESS command failed: {err}") from err

    async def charge_500w(call: ServiceCall) -> None:
        """Charge battery at 500 W for 60 seconds."""
        await send_command(-500, 60)

    async def charge_for(call: ServiceCall) -> None:
        """Charge at the requested power and duration."""
        await send_command(-call.data["power_w"], call.data["duration_seconds"])

    async def discharge_500w(call: ServiceCall) -> None:
        """Discharge battery at 500 W for 60 seconds."""
        await send_command(500, 60)

    async def stop_battery(call: ServiceCall) -> None:
        """Set battery power to zero."""
        await send_command(0, 60)

    hass.services.async_register(
        DOMAIN,
        "charge_500w",
        charge_500w,
    )

    hass.services.async_register(
        DOMAIN,
        "charge_for",
        charge_for,
        schema=vol.Schema(
            {
                vol.Required("power_w"): vol.All(
                    vol.Coerce(int),
                    vol.Range(min=100, max=2000),
                ),
                vol.Required("duration_seconds"): vol.All(
                    vol.Coerce(int),
                    vol.Range(min=60, max=7200),
                ),
            }
        ),
    )

    hass.services.async_register(
        DOMAIN,
        "discharge_500w",
        discharge_500w,
    )

    hass.services.async_register(
        DOMAIN,
        "stop",
        stop_battery,
    )

    return True


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
) -> bool:
    """Set up VitaPower Reader from a config entry."""

    gate = hass.data.setdefault("vitapower_reader_gate", asyncio.Lock())
    async with gate:
        if hass.data.get(DOMAIN):
            raise HomeAssistantError("Slechts één VitaPower Reader is toegestaan.")
        return await _start_reader(hass, entry)


async def _start_reader(hass, entry):
    coordinator = VitaPowerCoordinator(
        hass=hass,
        host=entry.data["host"],
        port=entry.data["port"],
        slave_id=entry.data["slave_id"],
        scan_interval=entry.data["scan_interval"],
    )

    try:
        await coordinator.async_config_entry_first_refresh()
    except BaseException:
        await coordinator.async_shutdown()
        raise

    hass.data.setdefault(DOMAIN, {})
    hass.data[DOMAIN][entry.entry_id] = coordinator

    try:
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    except BaseException:
        await coordinator.async_shutdown()
        hass.data[DOMAIN].pop(entry.entry_id, None)
        raise

    return True


async def async_unload_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
) -> bool:
    """Unload VitaPower Reader."""

    unload_ok = await hass.config_entries.async_unload_platforms(
        entry,
        PLATFORMS,
    )

    if unload_ok:
        async with hass.data["vitapower_reader_gate"]:
            coordinator = hass.data[DOMAIN][entry.entry_id]
            await coordinator.async_shutdown()
            del hass.data[DOMAIN][entry.entry_id]

    return unload_ok
