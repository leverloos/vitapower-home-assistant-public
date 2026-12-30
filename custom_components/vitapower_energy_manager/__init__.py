"""VitaPower Energy Manager integration."""

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .controller import Controller
from .coordinator import EnergyManagerCoordinator

PLATFORMS = [Platform.SENSOR]


async def async_setup(
    hass: HomeAssistant,
    config: dict,
) -> bool:
    """Set up the integration."""
    hass.data.setdefault(DOMAIN, {})

    async def set_power(call: ServiceCall) -> None:
        """Send a short command from the automatic controller."""
        await send(call.data["power_w"])

    async def send(power, frame=None):
        """One validation path for the Python loop and explicit service calls."""
        if frame is not None and power and not hass.data.get(DOMAIN):
            raise HomeAssistantError("VitaPower Manager not loaded")
        if power:
            if not hass.states.is_state("input_boolean.vitapower_automatisch", "on"):
                raise HomeAssistantError("VitaPower automatic control is off.")

            target = hass.states.get("sensor.vitapower_doelvermogen")
            try:
                requested = power if frame else (int(target.state) if target else 0)
            except ValueError:
                requested = 0

            if (
                abs(power) < 100
                or power * requested <= 0
                or abs(power) > abs(requested)
            ):
                raise HomeAssistantError("VitaPower command exceeds the current control target.")

            now = dt_util.utcnow()
            planned = power > 0 and (frame[1] if frame else target.attributes.get("gepland") is True)
            if planned:
                start = hass.states.get("input_datetime.vitapower_ontlaadstart")
                end = hass.states.get("input_datetime.vitapower_ontlaadeinde")
                if not (
                    hass.states.is_state("input_boolean.vitapower_ontlaadplanning", "on")
                    and not hass.states.is_state("input_boolean.meterkast_vitapower_laadplanning_actief", "on")
                    and start and end
                    and float(start.attributes.get("timestamp") or 0) <= now.timestamp()
                    < float(end.attributes.get("timestamp") or 0)
                ):
                    raise HomeAssistantError("VitaPower discharge schedule is inactive.")
            if power > 0 and not planned and not hass.states.is_state(
                "input_boolean.vitapower_ontladen_vrijgegeven", "on"
            ):
                raise HomeAssistantError("VitaPower automatic discharge is not enabled.")

            meter = hass.states.get("sensor.vitapower_shelly")
            soc = hass.states.get("sensor.batterijlading")
            window = hass.states.get("sensor.vitapower_prijsmodus")
            bms_limit = hass.states.get(
                "sensor.maximaal_laadvermogen_bms"
                if power < 0
                else "sensor.maximaal_ontlaadvermogen_bms"
            )

            if (
                meter is None
                or meter.state in ("unknown", "unavailable")
                or (now - meter.last_reported).total_seconds() > 3
                or not 0 <= now.timestamp()-meter.attributes.get("meetmoment",meter.last_reported.timestamp()) <= 3
                or soc is None
                or (now - soc.last_reported).total_seconds() > 30
                or (window is None and not frame)
                or bms_limit is None
                or (now - bms_limit.last_reported).total_seconds() > 30
            ):
                raise HomeAssistantError("VitaPower control inputs are unavailable or stale.")

            try:
                soc_value = float(soc.state)
                limit = float(bms_limit.state)
                window_end = float(frame[0]["until"] if frame else window.attributes["geldig_tot"])
                mode = frame[0]["mode"] if frame else window.state
            except (KeyError, TypeError, ValueError) as err:
                raise HomeAssistantError("VitaPower control inputs are invalid.") from err

            if (
                (not planned and (mode != ("laden" if power < 0 else "ontladen")
                                  or not now.timestamp() < window_end))
                or not abs(power) <= limit
                or not 0 <= soc_value <= 100  # Reader enforces configured SOC at write time.
            ):
                raise HomeAssistantError("VitaPower command is outside the active control limits.")

        readers = hass.data.get("vitapower_reader", {})
        reader = next(iter(readers.values()), None) if len(readers) == 1 else None
        if reader is None:
            raise HomeAssistantError("VitaPower Reader transport is not available.")

        try:
            await reader.async_set_power(power, duration_seconds=60)
        except Exception as err:
            raise HomeAssistantError(f"VitaPower automatic command failed: {err}") from err

    controller = Controller(hass, send)
    await controller.start()
    hass.services.async_register(
        DOMAIN,
        "set_power",
        set_power,
        schema=vol.Schema(
            {
                vol.Required("power_w"): vol.All(
                    vol.Coerce(int),
                    vol.Range(min=-2000, max=2000),
                )
            }
        ),
    )
    return True


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
) -> bool:
    """Set up the integration from a config entry."""
    coordinator = EnergyManagerCoordinator(
        hass=hass,
        entry=entry,
    )

    await coordinator.async_load_cost_basis()
    await coordinator.async_config_entry_first_refresh()

    hass.data.setdefault(DOMAIN, {})
    hass.data[DOMAIN][entry.entry_id] = coordinator

    await hass.config_entries.async_forward_entry_setups(
        entry,
        PLATFORMS,
    )

    return True


async def async_unload_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
) -> bool:
    """Unload the integration."""
    unload_ok = await hass.config_entries.async_unload_platforms(
        entry,
        PLATFORMS,
    )

    if unload_ok:
        hass.data[DOMAIN].pop(entry.entry_id, None)

    return unload_ok
