"""Config flow for VitaPower Energy Manager."""

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.config_entries import OptionsFlowWithReload
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import (
    DOMAIN,
    CONF_PRICE_ENTITY,
    CONF_EXPORT_PRICE_ENTITY,
    CONF_GRID_POWER_ENTITY,
    CONF_BATTERY_SOC_ENTITY,
    CONF_BATTERY_POWER_ENTITY,
    CONF_INITIAL_BATTERY_COST,
    CONF_ROUND_TRIP_EFFICIENCY,
    CONF_SELF_USE_THRESHOLD,
    CONF_EXPORT_THRESHOLD,
    CONF_MIN_SOC,
    CONF_MAX_CHARGE_POWER,
    CONF_MAX_DISCHARGE_POWER,
    CONF_SELF_USE_POWER_PERCENT,
    DEFAULT_EXPORT_PRICE_ENTITY,
    DEFAULT_INITIAL_BATTERY_COST,
    DEFAULT_ROUND_TRIP_EFFICIENCY,
    DEFAULT_SELF_USE_THRESHOLD,
    DEFAULT_EXPORT_THRESHOLD,
    DEFAULT_MIN_SOC,
    DEFAULT_MAX_CHARGE_POWER,
    DEFAULT_MAX_DISCHARGE_POWER,
    DEFAULT_SELF_USE_POWER_PERCENT,
)


class VitaPowerEnergyManagerConfigFlow(
    config_entries.ConfigFlow,
    domain=DOMAIN,
):
    """Handle the initial configuration."""

    VERSION = 1

    async def async_step_user(self, user_input=None):
        """Handle the initial setup."""
        if user_input is not None:
            return self.async_create_entry(
                title="VitaPower Energy Manager",
                data=user_input,
            )

        schema = vol.Schema(
            {
                vol.Required(CONF_PRICE_ENTITY): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain="sensor")
                ),
                vol.Required(CONF_GRID_POWER_ENTITY): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain="sensor")
                ),
                vol.Required(CONF_BATTERY_SOC_ENTITY): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain="sensor")
                ),
                vol.Required(CONF_BATTERY_POWER_ENTITY): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain="sensor")
                ),
            }
        )

        return self.async_show_form(
            step_id="user",
            data_schema=schema,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        """Return the options flow."""
        return VitaPowerEnergyManagerOptionsFlow()


class VitaPowerEnergyManagerOptionsFlow(OptionsFlowWithReload):
    """Handle strategy options and reload after changes."""

    async def async_step_init(self, user_input=None):
        """Manage energy management settings."""
        if user_input is not None:
            return self.async_create_entry(
                title="",
                data=user_input,
            )

        options = self.config_entry.options

        schema = vol.Schema(
            {
                vol.Required(
                    CONF_EXPORT_PRICE_ENTITY,
                    default=options.get(
                        CONF_EXPORT_PRICE_ENTITY,
                        DEFAULT_EXPORT_PRICE_ENTITY,
                    ),
                ): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain="sensor")
                ),
                vol.Required(
                    CONF_INITIAL_BATTERY_COST,
                    default=options.get(
                        CONF_INITIAL_BATTERY_COST,
                        DEFAULT_INITIAL_BATTERY_COST,
                    ),
                ): vol.All(
                    vol.Coerce(float),
                    vol.Range(min=-5, max=5),
                ),
                vol.Required(
                    CONF_ROUND_TRIP_EFFICIENCY,
                    default=options.get(
                        CONF_ROUND_TRIP_EFFICIENCY,
                        DEFAULT_ROUND_TRIP_EFFICIENCY,
                    ),
                ): vol.All(
                    vol.Coerce(int),
                    vol.Range(min=50, max=100),
                ),
                vol.Required(
                    CONF_SELF_USE_THRESHOLD,
                    default=options.get(
                        CONF_SELF_USE_THRESHOLD,
                        DEFAULT_SELF_USE_THRESHOLD,
                    ),
                ): vol.All(
                    vol.Coerce(int),
                    vol.Range(min=0, max=200),
                ),
                vol.Required(
                    CONF_EXPORT_THRESHOLD,
                    default=options.get(
                        CONF_EXPORT_THRESHOLD,
                        DEFAULT_EXPORT_THRESHOLD,
                    ),
                ): vol.All(
                    vol.Coerce(int),
                    vol.Range(min=0, max=500),
                ),
                vol.Required(
                    CONF_MIN_SOC,
                    default=options.get(
                        CONF_MIN_SOC,
                        DEFAULT_MIN_SOC,
                    ),
                ): vol.All(
                    vol.Coerce(int),
                    vol.Range(min=0, max=100),
                ),
                vol.Required(
                    CONF_MAX_CHARGE_POWER,
                    default=options.get(
                        CONF_MAX_CHARGE_POWER,
                        DEFAULT_MAX_CHARGE_POWER,
                    ),
                ): vol.All(
                    vol.Coerce(int),
                    vol.Range(min=0, max=10000),
                ),
                vol.Required(
                    CONF_MAX_DISCHARGE_POWER,
                    default=options.get(
                        CONF_MAX_DISCHARGE_POWER,
                        DEFAULT_MAX_DISCHARGE_POWER,
                    ),
                ): vol.All(
                    vol.Coerce(int),
                    vol.Range(min=0, max=10000),
                ),
                vol.Required(
                    CONF_SELF_USE_POWER_PERCENT,
                    default=options.get(
                        CONF_SELF_USE_POWER_PERCENT,
                        DEFAULT_SELF_USE_POWER_PERCENT,
                    ),
                ): vol.All(
                    vol.Coerce(int),
                    vol.Range(min=50, max=100),
                ),
            }
        )

        return self.async_show_form(
            step_id="init",
            data_schema=schema,
        )
