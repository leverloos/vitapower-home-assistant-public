"""Sensors for the AlphaESS VitaPower Reader."""

from dataclasses import dataclass

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfEnergy,
    UnitOfPower,
    UnitOfTemperature,
    UnitOfTime,
    UnitOfFrequency,
)
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN


@dataclass(frozen=True, kw_only=True)
class VitaPowerSensorDescription(SensorEntityDescription):
    """Description of a VitaPower sensor."""

    address: int
    count: int = 1
    scale: float = 1.0
    signed: bool = False
    diagnostic: bool = False


SENSORS = (
    # BATTERIJ
    VitaPowerSensorDescription(
        key="battery_voltage",
        address=0x0100,
        name="Batterijspanning",
        device_class=SensorDeviceClass.VOLTAGE,
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        state_class=SensorStateClass.MEASUREMENT,
        scale=0.1,
        suggested_display_precision=1,
    ),
    VitaPowerSensorDescription(
        key="battery_current",
        address=0x0101,
        name="Batterijstroom",
        device_class=SensorDeviceClass.CURRENT,
        native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
        state_class=SensorStateClass.MEASUREMENT,
        scale=0.1,
        signed=True,
        suggested_display_precision=1,
    ),
    VitaPowerSensorDescription(
        key="battery_soc",
        address=0x0102,
        name="Acculading",
        device_class=SensorDeviceClass.BATTERY,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        scale=0.1,
        suggested_display_precision=1,
    ),
    VitaPowerSensorDescription(
        key="battery_power",
        address=0x0126,
        name="Batterijvermogen",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        state_class=SensorStateClass.MEASUREMENT,
        signed=True,
    ),
    VitaPowerSensorDescription(
        key="battery_capacity",
        address=0x0119,
        name="Batterijcapaciteit",
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        scale=0.1,
        diagnostic=True,
    ),
    VitaPowerSensorDescription(
        key="battery_soh",
        address=0x011B,
        name="Batterijgezondheid SOH",
        native_unit_of_measurement=PERCENTAGE,
        scale=0.1,
        diagnostic=True,
    ),
    VitaPowerSensorDescription(
        key="battery_modules",
        address=0x0118,
        name="Aantal batterijmodules",
        diagnostic=True,
    ),
    VitaPowerSensorDescription(
        key="battery_max_charge_current",
        address=0x0111,
        name="Maximale laadstroom BMS",
        native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
        device_class=SensorDeviceClass.CURRENT,
        scale=0.1,
        diagnostic=True,
    ),
    VitaPowerSensorDescription(
        key="battery_max_discharge_current",
        address=0x0112,
        name="Maximale ontlaadstroom BMS",
        native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
        device_class=SensorDeviceClass.CURRENT,
        scale=0.1,
        diagnostic=True,
    ),
    VitaPowerSensorDescription(
        key="battery_max_charge_power",
        address=0x012C,
        name="Maximaal laadvermogen BMS",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        diagnostic=True,
    ),
    VitaPowerSensorDescription(
        key="battery_max_discharge_power",
        address=0x012D,
        name="Maximaal ontlaadvermogen BMS",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        diagnostic=True,
    ),
    VitaPowerSensorDescription(
        key="battery_remaining_time",
        address=0x0127,
        name="Resterende batterijtijd",
        native_unit_of_measurement=UnitOfTime.MINUTES,
        diagnostic=True,
    ),
    VitaPowerSensorDescription(
        key="battery_charge_energy",
        address=0x0120,
        count=2,
        name="Batterij laadenergie totaal",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        state_class=SensorStateClass.TOTAL_INCREASING,
        scale=0.1,
        diagnostic=True,
    ),
    VitaPowerSensorDescription(
        key="battery_discharge_energy",
        address=0x0122,
        count=2,
        name="Batterij ontlaadenergie totaal",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        state_class=SensorStateClass.TOTAL_INCREASING,
        scale=0.1,
        diagnostic=True,
    ),
    VitaPowerSensorDescription(
        key="battery_grid_charge_energy",
        address=0x0124,
        count=2,
        name="Batterij laadenergie vanuit net",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        state_class=SensorStateClass.TOTAL_INCREASING,
        scale=0.1,
        diagnostic=True,
    ),

    # CELDIAGNOSE
    VitaPowerSensorDescription(
        key="min_cell_pack",
        address=0x0105,
        name="Pack ID laagste celspanning",
        diagnostic=True,
    ),
    VitaPowerSensorDescription(
        key="min_cell_id",
        address=0x0106,
        name="Cel ID laagste celspanning",
        diagnostic=True,
    ),
    VitaPowerSensorDescription(
        key="min_cell_voltage",
        address=0x0107,
        name="Laagste celspanning",
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        scale=0.001,
        diagnostic=True,
    ),
    VitaPowerSensorDescription(
        key="max_cell_pack",
        address=0x0108,
        name="Pack ID hoogste celspanning",
        diagnostic=True,
    ),
    VitaPowerSensorDescription(
        key="max_cell_id",
        address=0x0109,
        name="Cel ID hoogste celspanning",
        diagnostic=True,
    ),
    VitaPowerSensorDescription(
        key="max_cell_voltage",
        address=0x010A,
        name="Hoogste celspanning",
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        scale=0.001,
        diagnostic=True,
    ),
    VitaPowerSensorDescription(
        key="min_cell_temp_pack",
        address=0x010B,
        name="Pack ID laagste celtemperatuur",
        diagnostic=True,
    ),
    VitaPowerSensorDescription(
        key="min_cell_temp_id",
        address=0x010C,
        name="Cel ID laagste celtemperatuur",
        diagnostic=True,
    ),
    VitaPowerSensorDescription(
        key="min_cell_temperature",
        address=0x010D,
        name="Laagste celtemperatuur",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        scale=0.1,
        diagnostic=True,
    ),
    VitaPowerSensorDescription(
        key="max_cell_temp_pack",
        address=0x010E,
        name="Pack ID hoogste celtemperatuur",
        diagnostic=True,
    ),
    VitaPowerSensorDescription(
        key="max_cell_temp_id",
        address=0x010F,
        name="Cel ID hoogste celtemperatuur",
        diagnostic=True,
    ),
    VitaPowerSensorDescription(
        key="max_cell_temperature",
        address=0x0110,
        name="Hoogste celtemperatuur",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        scale=0.1,
        diagnostic=True,
    ),

    # BATTERIJDIAGNOSE
    VitaPowerSensorDescription(
        key="battery_warning",
        address=0x011C,
        count=2,
        name="Batterijwaarschuwingen ruwe waarde",
        diagnostic=True,
    ),
    VitaPowerSensorDescription(
        key="battery_fault",
        address=0x011E,
        count=2,
        name="Batterijfouten ruwe waarde",
        diagnostic=True,
    ),

    # OMVORMER EN NET
    VitaPowerSensorDescription(
        key="inverter_voltage_l1",
        address=0x0400,
        name="Omvormer netspanning L1",
        device_class=SensorDeviceClass.VOLTAGE,
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        scale=0.1,
        diagnostic=True,
    ),
    VitaPowerSensorDescription(
        key="inverter_current_l1",
        address=0x0403,
        name="Omvormer netstroom L1",
        device_class=SensorDeviceClass.CURRENT,
        native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
        scale=0.1,
        signed=True,
        diagnostic=True,
    ),
    VitaPowerSensorDescription(
        key="inverter_power_l1",
        address=0x0406,
        count=2,
        name="Omvormervermogen L1",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        signed=True,
        diagnostic=True,
    ),
    VitaPowerSensorDescription(
        key="inverter_power_total",
        address=0x040C,
        count=2,
        name="Omvormervermogen totaal",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        signed=True,
    ),
    VitaPowerSensorDescription(
        key="backup_voltage_l1",
        address=0x040E,
        name="Backup spanning L1",
        device_class=SensorDeviceClass.VOLTAGE,
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        scale=0.1,
        diagnostic=True,
    ),
    VitaPowerSensorDescription(
        key="backup_current_l1",
        address=0x0411,
        name="Backup stroom L1",
        device_class=SensorDeviceClass.CURRENT,
        native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
        scale=0.1,
        diagnostic=True,
    ),
    VitaPowerSensorDescription(
        key="backup_power_total",
        address=0x041A,
        count=2,
        name="Backup vermogen totaal",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        diagnostic=True,
    ),
    VitaPowerSensorDescription(
        key="grid_frequency",
        address=0x041C,
        name="Netfrequentie",
        native_unit_of_measurement=UnitOfFrequency.HERTZ,
        scale=0.01,
        diagnostic=True,
    ),
    VitaPowerSensorDescription(
        key="inverter_temperature",
        address=0x0435,
        name="Omvormertemperatuur",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        scale=0.1,
    ),
    VitaPowerSensorDescription(
        key="inverter_warning",
        address=0x0436,
        count=2,
        name="Omvormerwaarschuwingen ruwe waarde",
        diagnostic=True,
    ),
    VitaPowerSensorDescription(
        key="inverter_fault",
        address=0x043A,
        count=2,
        name="Omvormerfouten ruwe waarde",
        diagnostic=True,
    ),
    VitaPowerSensorDescription(
        key="inverter_battery_voltage",
        address=0x0441,
        name="Omvormer batterijspanning",
        device_class=SensorDeviceClass.VOLTAGE,
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        diagnostic=True,
    ),
    VitaPowerSensorDescription(
        key="inverter_battery_current",
        address=0x0442,
        name="Omvormer batterijstroom",
        device_class=SensorDeviceClass.CURRENT,
        native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
        scale=0.1,
        signed=True,
        diagnostic=True,
    ),
    VitaPowerSensorDescription(
        key="inverter_battery_power",
        address=0x0443,
        name="Omvormer batterijvermogen",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        signed=True,
        diagnostic=True,
    ),
    VitaPowerSensorDescription(
        key="inverter_reactive_power",
        address=0x0444,
        count=2,
        name="Omvormer blindvermogen",
        native_unit_of_measurement="var",
        signed=True,
        diagnostic=True,
    ),
    VitaPowerSensorDescription(
        key="inverter_apparent_power",
        address=0x0446,
        count=2,
        name="Omvormer schijnbaar vermogen",
        native_unit_of_measurement="VA",
        signed=True,
        diagnostic=True,
    ),
    VitaPowerSensorDescription(
        key="inverter_frequency",
        address=0x0448,
        name="Omvormerfrequentie",
        native_unit_of_measurement=UnitOfFrequency.HERTZ,
        scale=0.01,
        diagnostic=True,
    ),
    VitaPowerSensorDescription(
        key="backup_frequency",
        address=0x0449,
        name="Backupfrequentie",
        native_unit_of_measurement=UnitOfFrequency.HERTZ,
        scale=0.01,
        diagnostic=True,
    ),
    VitaPowerSensorDescription(
        key="inverter_power_factor",
        address=0x044A,
        name="Omvormer powerfactor",
        scale=0.01,
        diagnostic=True,
    ),
    VitaPowerSensorDescription(
        key="system_fault",
        address=0x08D4,
        count=2,
        name="Systeemfouten ruwe waarde",
        diagnostic=True,
    ),
)


async def async_setup_entry(hass, entry, async_add_entities):
    """Set up VitaPower sensors."""

    coordinator = hass.data[DOMAIN][entry.entry_id]

    async_add_entities(
        VitaPowerSensor(coordinator, entry, description)
        for description in SENSORS
    )


class VitaPowerSensor(CoordinatorEntity, SensorEntity):
    """Representation of a VitaPower sensor."""

    entity_description: VitaPowerSensorDescription

    def __init__(self, coordinator, entry, description):
        """Initialize the sensor."""

        super().__init__(coordinator)

        self.entity_description = description

        self._attr_unique_id = (
            f"{entry.entry_id}_{description.key}"
        )

        self._attr_has_entity_name = True

        if description.diagnostic:
            self._attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def native_value(self):
        """Decode the Modbus register value."""

        description = self.entity_description
        data = self.coordinator.data

        if data is None:
            return None

        registers = [
            data.get(description.address + offset)
            for offset in range(description.count)
        ]

        if any(value is None for value in registers):
            return None

        if description.count == 1:
            value = registers[0]
        else:
            value = (registers[0] << 16) | registers[1]

        if description.signed:
            bits = description.count * 16
            sign_bit = 1 << (bits - 1)

            if value & sign_bit:
                value -= 1 << bits

        value = value * description.scale

        if description.scale != 1:
            return round(value, 3)

        return value
