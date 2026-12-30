"""Coordinator for VitaPower Energy Manager."""

from datetime import timedelta
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import (
    DataUpdateCoordinator,
    UpdateFailed,
)

from .const import (
    DOMAIN,
    CONF_PRICE_ENTITY,
    CONF_EXPORT_PRICE_ENTITY,
    CONF_GRID_POWER_ENTITY,
    CONF_BATTERY_SOC_ENTITY,
    CONF_BATTERY_POWER_ENTITY,
    CONF_INITIAL_BATTERY_COST,
    DEFAULT_EXPORT_PRICE_ENTITY,
    DEFAULT_INITIAL_BATTERY_COST,
    DEFAULT_SCAN_INTERVAL,
    BATTERY_POWER_DEADBAND_W,
    SOC_DELTA_THRESHOLD,
)
from .decision_engine import calculate_decision

_LOGGER = logging.getLogger(__name__)


class EnergyManagerCoordinator(DataUpdateCoordinator):
    """Read source sensors and calculate a read-only energy recommendation."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Initialize coordinator and persistent battery cost basis."""
        self.entry = entry
        self._cost_store = Store(
            hass,
            1,
            f"{DOMAIN}.{entry.entry_id}.battery_cost",
        )
        self.average_battery_purchase_price = float(
            entry.options.get(
                CONF_INITIAL_BATTERY_COST,
                DEFAULT_INITIAL_BATTERY_COST,
            )
        )
        self._last_soc: float | None = None
        self._cost_store_loaded = False

        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(seconds=DEFAULT_SCAN_INTERVAL),
        )

    async def async_load_cost_basis(self) -> None:
        """Restore the average battery purchase price from HA storage."""
        stored = await self._cost_store.async_load()
        if isinstance(stored, dict):
            try:
                value = float(stored.get("average_battery_purchase_price"))
            except (TypeError, ValueError):
                value = None
            if value is not None and -5 <= value <= 5:
                self.average_battery_purchase_price = value

        self._cost_store_loaded = True

    def _get_sensor_data(self, entity_id: str) -> dict[str, Any]:
        """Read a Home Assistant sensor and copy its attributes."""
        state = self.hass.states.get(entity_id)

        if state is None:
            return {
                "entity_id": entity_id,
                "value": None,
                "available": False,
                "attributes": {},
            }

        try:
            value = float(state.state)
        except (TypeError, ValueError):
            value = None

        available = (
            state.state not in ("unknown", "unavailable")
            and value is not None
        )

        return {
            "entity_id": entity_id,
            "value": value,
            "available": available,
            "attributes": dict(state.attributes),
        }

    async def _update_average_purchase_price(
        self,
        battery_soc: dict[str, Any],
        battery_power: dict[str, Any],
        import_price: dict[str, Any],
    ) -> None:
        """Update the weighted average when SOC rises during charging.

        SOC percentage is used as a relative energy quantity, so the exact
        nominal battery capacity is not needed for this weighted average.
        The update is intentionally approximate because AlphaESS SOC readings
        are quantized and may not change on every coordinator refresh.
        """
        if not self._cost_store_loaded:
            return
        if not (
            battery_soc.get("available")
            and battery_power.get("available")
            and import_price.get("available")
        ):
            return

        current_soc = float(battery_soc["value"])
        current_power = float(battery_power["value"])
        current_price = float(import_price["value"])

        if self._last_soc is None:
            self._last_soc = current_soc
            return

        previous_soc = self._last_soc
        self._last_soc = current_soc
        soc_increase = current_soc - previous_soc

        if (
            soc_increase < SOC_DELTA_THRESHOLD
            or current_power > -BATTERY_POWER_DEADBAND_W
            or current_soc <= 0
        ):
            return

        old_price = self.average_battery_purchase_price
        self.average_battery_purchase_price = (
            old_price * previous_soc + current_price * soc_increase
        ) / current_soc

        try:
            await self._cost_store.async_save(
                {
                    "average_battery_purchase_price": round(
                        self.average_battery_purchase_price,
                        7,
                    )
                }
            )
        except Exception:  # noqa: BLE001
            # A storage hiccup must not make live sensor readings unavailable.
            _LOGGER.exception("Could not save battery cost basis")

        _LOGGER.debug(
            "Updated average battery purchase price to %.5f EUR/kWh",
            self.average_battery_purchase_price,
        )

    async def _async_update_data(self) -> dict[str, Any]:
        """Fetch inputs, update cost basis, and calculate recommendation."""
        try:
            export_price_entity = (
                self.entry.options.get(CONF_EXPORT_PRICE_ENTITY)
                or self.entry.data.get(CONF_EXPORT_PRICE_ENTITY)
                or DEFAULT_EXPORT_PRICE_ENTITY
            )

            data: dict[str, Any] = {
                "price": self._get_sensor_data(
                    self.entry.data[CONF_PRICE_ENTITY]
                ),
                "export_price": self._get_sensor_data(
                    export_price_entity
                ),
                "grid_power": self._get_sensor_data(
                    self.entry.data[CONF_GRID_POWER_ENTITY]
                ),
                "battery_soc": self._get_sensor_data(
                    self.entry.data[CONF_BATTERY_SOC_ENTITY]
                ),
                "battery_power": self._get_sensor_data(
                    self.entry.data[CONF_BATTERY_POWER_ENTITY]
                ),
            }

            await self._update_average_purchase_price(
                data["battery_soc"],
                data["battery_power"],
                data["price"],
            )

            # Apply the same user limits to the independent read-only recommendation.
            options = dict(self.entry.options)
            for key, setting in (
                ("min_soc", "soc_min"), ("max_soc", "soc_max"),
                ("max_charge_power", "laden_w"), ("max_discharge_power", "ontladen_w"),
                ("self_use_power_percent", "huis_pct"), ("self_use_threshold", "voordeel_pct"),
            ):
                item = self.hass.states.get("input_select.vitapower_" + setting)
                if item and item.state.isdigit():
                    options[key] = int(item.state)

            data["decision"] = calculate_decision(
                data=data,
                options=options,
                average_battery_purchase_price=(
                    self.average_battery_purchase_price
                ),
            )
            return data

        except Exception as err:
            raise UpdateFailed(
                f"Could not update VitaPower energy data: {err}"
            ) from err
