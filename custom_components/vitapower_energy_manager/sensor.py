"""Sensors for VitaPower Energy Manager."""

from homeassistant.components.sensor import (
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, UnitOfPower
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN


PRICE_ATTRIBUTE_KEYS = (
    "price",
    "site_price",
    "value",
    "currency",
    "unit_of_measurement",
    "tomorrow_valid",
    "average_today",
    "lowest_today",
    "highest_today",
    "average_tomorrow",
    "lowest_tomorrow",
    "highest_tomorrow",
    "raw_today",
    "raw_tomorrow",
)


async def async_setup_entry(hass, entry, async_add_entities):
    """Set up VitaPower Energy Manager sensors."""
    coordinator = hass.data[DOMAIN][entry.entry_id]

    async_add_entities(
        [
            SourceSensor(coordinator, "price", "Energieprijs", "price", "EUR/kWh"),
            SourceSensor(
                coordinator,
                "export_price",
                "Terugleverprijs",
                "export_price",
                "EUR/kWh",
            ),
            SourceSensor(
                coordinator,
                "grid_power",
                "Netvermogen",
                "grid_power",
                UnitOfPower.WATT,
            ),
            SourceSensor(
                coordinator,
                "battery_soc",
                "Batterijlading",
                "battery_soc",
                PERCENTAGE,
            ),
            SourceSensor(
                coordinator,
                "battery_power",
                "Batterijvermogen",
                "battery_power",
                UnitOfPower.WATT,
            ),
            DecisionSensor(coordinator),
            RecommendationPowerSensor(coordinator),
            EstimatedHousePowerSensor(coordinator),
            BatteryCostSensor(coordinator),
            EnergyManagerStatusSensor(coordinator),
        ]
    )


class SourceSensor(CoordinatorEntity, SensorEntity):
    """Expose a source sensor selected by the user."""

    _attr_has_entity_name = True
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator, data_key, name, unique_id, unit):
        """Initialize the source sensor."""
        super().__init__(coordinator)
        self.data_key = data_key
        self._attr_name = name
        self._attr_unique_id = f"{DOMAIN}_{unique_id}"
        self._attr_native_unit_of_measurement = unit

    @property
    def available(self) -> bool:
        """Return whether the selected source is available."""
        if not super().available or not self.coordinator.data:
            return False
        sensor_data = self.coordinator.data.get(self.data_key, {})
        return bool(sensor_data.get("available", False))

    @property
    def native_value(self):
        """Return the source value."""
        if not self.available:
            return None
        return self.coordinator.data[self.data_key].get("value")

    @property
    def extra_state_attributes(self):
        """Expose the hourly price forecasts for price sensors."""
        if self.data_key not in ("price", "export_price"):
            return {}
        if not self.coordinator.data:
            return {}

        attributes = self.coordinator.data.get(
            self.data_key,
            {},
        ).get("attributes", {})

        return {
            key: attributes[key]
            for key in PRICE_ATTRIBUTE_KEYS
            if key in attributes
        }


class DecisionSensor(CoordinatorEntity, SensorEntity):
    """Expose the current simulated decision."""

    _attr_has_entity_name = True
    _attr_name = "Beslissing"
    _attr_icon = "mdi:brain"

    def __init__(self, coordinator):
        super().__init__(coordinator)
        self._attr_unique_id = f"{DOMAIN}_decision"

    @property
    def native_value(self):
        if not self.coordinator.data:
            return "Gegevens laden"
        decision = self.coordinator.data.get("decision", {})
        return decision.get("action", "GEEN BESLISSING")

    @property
    def extra_state_attributes(self):
        if not self.coordinator.data:
            return {}
        decision = self.coordinator.data.get("decision", {})
        return {
            "reden": decision.get("reason"),
            "simulatie": True,
            "aansturing_actief": False,
            "toekomstige_prijzen_beschikbaar": decision.get(
                "future_price_data_available", False
            ),
            "laagste_toekomstige_inkoopprijs": decision.get("future_buy_min"),
            "hoogste_toekomstige_inkoopprijs": decision.get("future_buy_max"),
            "hoogste_toekomstige_terugleverprijs": decision.get(
                "future_export_max"
            ),
        }


class RecommendationPowerSensor(CoordinatorEntity, SensorEntity):
    """Expose the recommended AC power, without sending a command."""

    _attr_has_entity_name = True
    _attr_name = "Adviesvermogen"
    _attr_native_unit_of_measurement = UnitOfPower.WATT
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_icon = "mdi:flash-outline"

    def __init__(self, coordinator):
        super().__init__(coordinator)
        self._attr_unique_id = f"{DOMAIN}_recommended_power"

    @property
    def native_value(self):
        if not self.coordinator.data:
            return None
        return self.coordinator.data.get("decision", {}).get(
            "recommended_power_w"
        )

    @property
    def extra_state_attributes(self):
        return {
            "betekenis": (
                "Positief = AC-ontladen; negatief = AC-laden. "
                "Alleen simulatie, geen opdracht verstuurd."
            )
        }


class EstimatedHousePowerSensor(CoordinatorEntity, SensorEntity):
    """Expose the estimated total household AC demand."""

    _attr_has_entity_name = True
    _attr_name = "Geschat huisverbruik"
    _attr_native_unit_of_measurement = UnitOfPower.WATT
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_icon = "mdi:home-lightning-bolt"

    def __init__(self, coordinator):
        super().__init__(coordinator)
        self._attr_unique_id = f"{DOMAIN}_estimated_house_power"

    @property
    def native_value(self):
        if not self.coordinator.data:
            return None
        return self.coordinator.data.get("decision", {}).get(
            "estimated_house_power_w"
        )

    @property
    def extra_state_attributes(self):
        return {
            "methode": (
                "P1-netvermogen gecorrigeerd met geschat AC-batterijvermogen. "
                "De efficiëntie is voorlopig een instelbare schatting."
            )
        }


class BatteryCostSensor(CoordinatorEntity, SensorEntity):
    """Expose the estimated average purchase price of stored energy."""

    _attr_has_entity_name = True
    _attr_name = "Gemiddelde batterijkostprijs"
    _attr_native_unit_of_measurement = "EUR/kWh"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_icon = "mdi:cash-check"

    def __init__(self, coordinator):
        super().__init__(coordinator)
        self._attr_unique_id = f"{DOMAIN}_average_battery_purchase_price"

    @property
    def native_value(self):
        if not self.coordinator.data:
            return None
        decision = self.coordinator.data.get("decision", {})
        return decision.get("average_battery_purchase_price")

    @property
    def extra_state_attributes(self):
        if not self.coordinator.data:
            return {}
        decision = self.coordinator.data.get("decision", {})
        return {
            "geschatte_kostprijs_per_geleverde_kWh": decision.get(
                "effective_energy_cost"
            ),
            "startwaarde": "€0,40/kWh, tenzij later aangepast in opties",
        }


class EnergyManagerStatusSensor(CoordinatorEntity, SensorEntity):
    """Show the state of automatic control and the model inputs."""

    _attr_has_entity_name = True
    _attr_name = "Status"
    _attr_icon = "mdi:home-battery"

    def __init__(self, coordinator):
        super().__init__(coordinator)
        self._attr_unique_id = f"{DOMAIN}_status"

    @property
    def native_value(self):
        if not self.coordinator.data:
            return "Gegevens laden"

        if self.hass.states.is_state("input_boolean.vitapower_automatisch", "on"):
            return "Automatische regeling ingeschakeld"

        required = (
            "price",
            "export_price",
            "grid_power",
            "battery_soc",
            "battery_power",
        )
        missing = [
            key
            for key in required
            if not self.coordinator.data.get(key, {}).get("available", False)
        ]
        if missing:
            return "Wacht op sensorgegevens"
        return "Simulatie - aansturing uitgeschakeld"

    @property
    def extra_state_attributes(self):
        active = self.hass.states.is_state("input_boolean.vitapower_automatisch", "on")
        if not self.coordinator.data:
            return {"simulatiemodus": not active, "automatische_aansturing": active}

        decision = self.coordinator.data.get("decision", {})
        options = self.coordinator.entry.options

        return {
            "simulatiemodus": not active,
            "automatische_aansturing": active,
            "voorgestelde_actie": decision.get("action"),
            "reden": decision.get("reason"),
            "gemeten_netvermogen_w": decision.get("current_grid_power"),
            "geschat_huisverbruik_w": decision.get("estimated_house_power_w"),
            "adviesvermogen_ac_w": decision.get("recommended_power_w"),
            "gemiddelde_batterijkostprijs_eur_kwh": decision.get(
                "average_battery_purchase_price"
            ),
            "kostprijs_geleverde_energie_eur_kwh": decision.get(
                "effective_energy_cost"
            ),
            "eigen_verbruik_drempel_eur_kwh": decision.get(
                "self_use_price_threshold"
            ),
            "teruglever_drempel_eur_kwh": decision.get(
                "export_price_threshold"
            ),
            "inkoop_drempel_procent": options.get("self_use_threshold", 20),
            "teruglever_drempel_procent": options.get("export_threshold", 100),
            "minimale_soc_procent": options.get("min_soc", 20),
            "maximaal_laadvermogen_w": options.get("max_charge_power", 2000),
            "maximaal_ontlaadvermogen_w": options.get("max_discharge_power", 2000),
            "doel_eigen_verbruik_procent": options.get(
                "self_use_power_percent", 90
            ),
            "round_trip_efficiency_procent": options.get(
                "round_trip_efficiency", 90
            ),
        }
