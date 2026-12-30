"""Constants for VitaPower Energy Manager."""

DOMAIN = "vitapower_energy_manager"

CONF_PRICE_ENTITY = "price_entity"
CONF_EXPORT_PRICE_ENTITY = "export_price_entity"
CONF_GRID_POWER_ENTITY = "grid_power_entity"
CONF_BATTERY_SOC_ENTITY = "battery_soc_entity"
CONF_BATTERY_POWER_ENTITY = "battery_power_entity"

CONF_INITIAL_BATTERY_COST = "initial_battery_cost"
CONF_ROUND_TRIP_EFFICIENCY = "round_trip_efficiency"
CONF_SELF_USE_THRESHOLD = "self_use_threshold"
CONF_EXPORT_THRESHOLD = "export_threshold"
CONF_MIN_SOC = "min_soc"
CONF_MAX_CHARGE_POWER = "max_charge_power"
CONF_MAX_DISCHARGE_POWER = "max_discharge_power"
CONF_SELF_USE_POWER_PERCENT = "self_use_power_percent"

DEFAULT_EXPORT_PRICE_ENTITY = (
    "sensor.meterkast_budget_thuis_prijzen_huidige_terugleverprijs"
)
DEFAULT_SCAN_INTERVAL = 10

DEFAULT_INITIAL_BATTERY_COST = 0.40
DEFAULT_ROUND_TRIP_EFFICIENCY = 90
DEFAULT_SELF_USE_THRESHOLD = 20
DEFAULT_EXPORT_THRESHOLD = 100
DEFAULT_MIN_SOC = 20
DEFAULT_MAX_CHARGE_POWER = 2000
DEFAULT_MAX_DISCHARGE_POWER = 2000
DEFAULT_SELF_USE_POWER_PERCENT = 90

# Ignore tiny power fluctuations when determining charge/discharge direction.
BATTERY_POWER_DEADBAND_W = 20
GRID_POWER_DEADBAND_W = 20

# A small tolerance avoids missing a cheapest-hour match due to float rounding.
PRICE_TOLERANCE_EUR_KWH = 0.001

# SOC changes smaller than this are treated as sensor noise.
SOC_DELTA_THRESHOLD = 0.05
