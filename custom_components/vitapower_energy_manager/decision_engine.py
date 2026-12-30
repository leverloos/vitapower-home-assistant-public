"""Read-only energy decision logic for VitaPower Energy Manager."""

from __future__ import annotations

from datetime import datetime
from math import sqrt
from typing import Any

from homeassistant.util import dt as dt_util

from .const import PRICE_TOLERANCE_EUR_KWH


def _number(value: Any) -> float | None:
    """Return a finite float or None."""
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    if result != result or result in (float("inf"), float("-inf")):
        return None
    return result


def _record_price(record: dict[str, Any], *, export: bool) -> float | None:
    """Extract a price from a Budget Thuis hourly record."""
    keys = ("value", "price") if export else ("price", "value")
    for key in keys:
        if key in record:
            value = _number(record.get(key))
            if value is not None:
                return value
    return None


def _future_prices(
    sensor_data: dict[str, Any],
    now: datetime,
    *,
    export: bool,
) -> list[tuple[datetime, float]]:
    """Parse future hourly prices, ignoring the current and past hours."""
    attributes = sensor_data.get("attributes", {})
    current_hour = now.replace(minute=0, second=0, microsecond=0)
    results: list[tuple[datetime, float]] = []

    for attribute in ("raw_today", "raw_tomorrow"):
        records = attributes.get(attribute, [])
        if not isinstance(records, list):
            continue

        for record in records:
            if not isinstance(record, dict):
                continue

            start_raw = record.get("start")
            if not isinstance(start_raw, str):
                continue

            start = dt_util.parse_datetime(start_raw)
            if start is None:
                continue
            if start.tzinfo is None:
                start = start.replace(tzinfo=now.tzinfo)
            if start <= current_hour:
                continue

            price = _record_price(record, export=export)
            if price is not None:
                results.append((start, price))

    results.sort(key=lambda item: item[0])
    return results


def calculate_decision(
    data: dict[str, Any],
    options: dict[str, Any],
    average_battery_purchase_price: float,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Calculate a proposed action without controlling the battery."""
    now = now or dt_util.now()

    import_sensor = data.get("price", {})
    export_sensor = data.get("export_price", {})
    grid_sensor = data.get("grid_power", {})
    soc_sensor = data.get("battery_soc", {})
    battery_sensor = data.get("battery_power", {})

    required = {
        "inkoopprijs": import_sensor,
        "terugleverprijs": export_sensor,
        "netvermogen": grid_sensor,
        "batterij-SOC": soc_sensor,
        "batterijvermogen": battery_sensor,
    }
    missing = [
        label
        for label, sensor in required.items()
        if not sensor.get("available") or sensor.get("value") is None
    ]

    result: dict[str, Any] = {
        "action": "GEEN BESLISSING",
        "reason": "Wacht op geldige sensorgegevens: " + ", ".join(missing),
        "recommended_power_w": 0,
        "estimated_house_power_w": None,
        "average_battery_purchase_price": average_battery_purchase_price,
        "effective_energy_cost": None,
        "self_use_price_threshold": None,
        "export_price_threshold": None,
        "current_import_price": import_sensor.get("value"),
        "current_export_price": export_sensor.get("value"),
        "current_grid_power": grid_sensor.get("value"),
        "battery_soc": soc_sensor.get("value"),
        "future_buy_min": None,
        "future_buy_max": None,
        "future_export_max": None,
        "future_price_data_available": False,
        "round_trip_efficiency_percent": options.get("round_trip_efficiency", 90),
        "self_use_power_percent": options.get("self_use_power_percent", 90),
    }
    if missing:
        return result

    import_price = float(import_sensor["value"])
    export_price = float(export_sensor["value"])
    grid_power = float(grid_sensor["value"])
    battery_power_dc = float(battery_sensor["value"])
    soc = float(soc_sensor["value"])

    rte_percent = float(options.get("round_trip_efficiency", 90))
    rte = min(1.0, max(0.5, rte_percent / 100.0))
    one_way_efficiency = sqrt(rte)

    self_use_threshold_percent = float(options.get("self_use_threshold", 20))
    export_threshold_percent = float(options.get("export_threshold", 100))
    min_soc = float(options.get("min_soc", 20))
    max_charge_power = max(0, int(options.get("max_charge_power", 2000)))
    max_discharge_power = max(0, int(options.get("max_discharge_power", 2000)))
    self_use_power_percent = min(
        100,
        max(50, int(options.get("self_use_power_percent", 90))),
    )

    # The source battery-power sensor is treated as DC. P1 is AC at the grid.
    # This estimates house demand by adding battery AC output or subtracting
    # battery AC charging demand from the P1 reading.
    if battery_power_dc >= 0:
        battery_ac_discharge = battery_power_dc * one_way_efficiency
        battery_ac_charge = 0.0
    else:
        battery_ac_discharge = 0.0
        battery_ac_charge = abs(battery_power_dc) / one_way_efficiency

    estimated_house_power = max(
        0.0,
        grid_power + battery_ac_discharge - battery_ac_charge,
    )

    # The purchase price is the cost paid for incoming energy. Divide by the
    # round-trip efficiency to estimate the cost of one kWh delivered back as AC.
    effective_energy_cost = average_battery_purchase_price / rte
    self_use_threshold = effective_energy_cost * (
        1 + self_use_threshold_percent / 100
    )
    export_threshold = effective_energy_cost * (
        1 + export_threshold_percent / 100
    )

    future_buy = _future_prices(import_sensor, now, export=False)
    future_export = _future_prices(export_sensor, now, export=True)
    future_buy_values = [price for _, price in future_buy]
    future_export_values = [price for _, price in future_export]

    future_buy_min = min(future_buy_values) if future_buy_values else None
    future_buy_max = max(future_buy_values) if future_buy_values else None
    future_export_max = max(future_export_values) if future_export_values else None

    result.update(
        {
            "reason": "Geen voordelige laad- of ontlaadactie gevonden.",
            "estimated_house_power_w": round(estimated_house_power, 1),
            "effective_energy_cost": round(effective_energy_cost, 5),
            "self_use_price_threshold": round(self_use_threshold, 5),
            "export_price_threshold": round(export_threshold, 5),
            "future_buy_min": future_buy_min,
            "future_buy_max": future_buy_max,
            "future_export_max": future_export_max,
            "future_price_data_available": bool(future_buy_values),
        }
    )

    # Reserve protection always takes precedence over discharging.
    if not 10 <= min_soc < float(options.get("max_soc", 100)) <= 100 or not 0 <= soc <= 100:
        result["reason"] = "Wacht op geldige accugrenzen en acculading."
        return result
    at_reserve = soc <= min_soc
    if at_reserve:
        max_discharge_power = 0

    # Prefer supplying the home before considering deliberate grid export.
    if max_discharge_power and import_price >= self_use_threshold and estimated_house_power > 20:
        target_ac_power = min(
            estimated_house_power * self_use_power_percent / 100,
            max_discharge_power,
        )
        result.update(
            {
                "action": "EIGEN VERBRUIK",
                "reason": (
                    f"Inkoopprijs €{import_price:.5f}/kWh is minstens "
                    f"{self_use_threshold_percent:.0f}% hoger dan de "
                    "geschatte geleverde kostprijs. Ontladen voor eigen verbruik "
                    f"met {self_use_power_percent}% van de geschatte huisvraag."
                ),
                "recommended_power_w": round(target_ac_power),
            }
        )
        return result

    # Grid export is only proposed when the actual export price clears its
    # configured threshold. It remains a simulation recommendation only.
    if export_price >= export_threshold and max_discharge_power > 0:
        result.update(
            {
                "action": "TERUGLEVEREN",
                "reason": (
                    f"Terugleverprijs €{export_price:.5f}/kWh is minstens "
                    f"{export_threshold_percent:.0f}% hoger dan de "
                    "geschatte geleverde kostprijs."
                ),
                "recommended_power_w": max_discharge_power,
            }
        )
        return result

    # Only charge when the current purchase hour is the cheapest known future
    # hour and a later use/export opportunity clears the configured margin.
    if soc < min(99.5, float(options.get("max_soc", 100))) and max_charge_power > 0:
        is_cheapest_known_hour = (
            future_buy_min is not None
            and import_price <= future_buy_min + PRICE_TOLERANCE_EUR_KWH
        )
        future_self_use_opportunity = (
            future_buy_max is not None
            and future_buy_max >= import_price / rte
            * (1 + self_use_threshold_percent / 100)
        )
        future_export_opportunity = (
            future_export_max is not None
            and future_export_max >= import_price / rte
            * (1 + export_threshold_percent / 100)
        )

        if is_cheapest_known_hour and (
            future_self_use_opportunity or future_export_opportunity
        ):
            opportunity = (
                "toekomstig eigen verbruik"
                if future_self_use_opportunity
                else "toekomstige teruglevering"
            )
            result.update(
                {
                    "action": "LADEN",
                    "reason": (
                        "Huidige inkoopprijs is de laagste bekende toekomstige "
                        f"uurprijs en er is een rendabele kans voor {opportunity}."
                    ),
                    "recommended_power_w": -max_charge_power,
                }
            )
            return result

        if not future_buy_values:
            result["reason"] = (
                "Geen toekomstige uurprijzen beschikbaar. Laden wordt uitgesteld "
                "tot er voldoende prijsinformatie is."
            )
        elif not is_cheapest_known_hour:
            result["reason"] = (
                "Een later bekend uur is goedkoper. Wachten met laden."
            )
        else:
            result["reason"] = (
                "Huidige prijs is laag, maar de bekende toekomstige prijzen "
                "laten nog niet het ingestelde voordeel zien."
            )

    if at_reserve:
        result.update(action="RESERVE", reason="Ondergrens bereikt. Wacht op een geschikt laaduur.")
        return result
    result["action"] = "WACHTEN"
    result["recommended_power_w"] = 0
    return result
