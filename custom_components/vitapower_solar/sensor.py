"""Uurprognose voor PV, uitsluitend als simulatie."""
import asyncio
from datetime import timedelta
import logging
from math import isfinite

from homeassistant.components.sensor import SensorEntity
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import CoordinatorEntity, DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt
from .knmi import radiation, tilted
from .config_flow import COUNT, LIMIT, LOSS, FIELDS

_LOGGER = logging.getLogger(__name__)

async def forecast(hass, cfg, knmi=False):
    now = dt.now()
    today = now.date()
    tomorrow = today + timedelta(days=1)
    planes = {}
    wp = 0
    for i in range(1, int(cfg[COUNT])+1):
        count, power, tilt, direction, shade = [cfg[f"Dak {i} · {key}"] for key,*_ in FIELDS]
        if count:
            wp += count * power
            key = (int(tilt), int(direction)-180)
            planes[key] = planes.get(key, 0) + count*power*(1-shade/100)
    # Use one labelled reference roof until the user enters actual panels.
    if not wp:
        planes = {(35,0):1000}
    series = {}
    meta = {}
    if knmi:
        lat = round(hass.config.latitude,2)
        lon = round(hass.config.longitude,2)
        run,ghi,warning,size,stats = await radiation(hass,lat,lon,cfg.get("api_key"))
        meta = {"modeltijd":dt.as_local(dt.utc_from_timestamp(run)).isoformat(),
                "melding":warning,"download_mb":round(size/1e6,1),"overdracht":stats}
        for ts,flux in ghi.items():
            local = dt.as_local(dt.utc_from_timestamp(ts))
            if today<=local.date()<=tomorrow:
                series[ts]=sum(tilted(ts,flux,lat,lon,t,a)*power for (t,a),power in planes.items())/1000*(1-cfg[LOSS]/100)
    for (tilt, azimuth), effective in ([] if knmi else planes.items()):
        params = dict(latitude=round(hass.config.latitude,2),
                      longitude=round(hass.config.longitude,2),
                      hourly="global_tilted_irradiance", tilt=tilt, azimuth=azimuth,
                      timeformat="unixtime",past_days=1,forecast_days=4,timezone="GMT")
        async with async_get_clientsession(hass).get(
            "https://api.open-meteo.com/v1/forecast",params=params,timeout=15
        ) as response:
            response.raise_for_status()
            hourly = (await response.json())["hourly"]
        values = {}
        for stamp,gti in zip(hourly["time"],hourly["global_tilted_irradiance"],strict=True):
            # The API reports the mean for the preceding hour.
            start = dt.as_local(dt.utc_from_timestamp(stamp-3600))
            if today <= start.date() <= tomorrow and gti is not None and isfinite(gti):
                values[stamp-3600] = max(0,gti)*effective/1000*(1-cfg[LOSS]/100)
        if len(values) < 47:
            raise ValueError("Onvolledige instraling")
        for ts, watts in values.items():
            series[ts] = series.get(ts,0)+watts
    results = {"vandaag":0.0,"morgen":0.0,"piek":0,"wp":wp,"uren":{}}
    for ts, watts in sorted(series.items()):
        start = dt.as_local(dt.utc_from_timestamp(ts))
        ac = min(watts, cfg[LIMIT] or watts)
        day = "vandaag" if start.date()==today else "morgen"
        results[day] += ac/1000
        if day == "vandaag":
            results["piek"] = max(results["piek"],round(ac))
        results["uren"][start.isoformat()] = round(ac)
    for offset,key in enumerate(("vandaag","morgen")):
        day = dt.start_of_local_day(today+timedelta(days=offset))
        end = dt.start_of_local_day(today+timedelta(days=offset+1))
        if not all(ts in series for ts in range(int(day.timestamp()),int(end.timestamp()),3600)):
            results[key]=None
            if not offset:
                results["piek"]=None
    results["meta"]={**meta,"opgehaald":now.isoformat(),"referentie":not wp}
    return results


async def async_setup_entry(hass, entry, async_add_entities):
    for knmi in (False,True):
        async def update(source=knmi):
            try:
                return await forecast(hass,entry.options,source)
            except Exception as err:
                reason = str(err)[:110] if type(err) is ValueError else type(err).__name__
                _LOGGER.warning("Zonsimulatie %s: %s","KNMI" if source else "Open-Meteo",reason)
                return {"uren":{}, "meta":{"melding":reason}}
        coord = DataUpdateCoordinator(
            hass, _LOGGER, name="vitapower_solar_knmi" if knmi else "vitapower_solar",
            config_entry=entry,update_method=update,update_interval=timedelta(hours=1))
        coord.data = {"uren":{}, "meta":{"melding":"Ophalen…"}}
        keys = [("vandaag","kWh"),("morgen","kWh"),("piek","W")]
        if not knmi:
            keys.append(("wp","Wp"))
        async_add_entities([Simulation(coord,entry,key,unit,knmi) for key,unit in keys])
        entry.async_create_background_task(hass,coord.async_refresh(),"Zonsimulatie ophalen")

class Simulation(CoordinatorEntity,SensorEntity):
    _attr_icon = "mdi:solar-power"
    def __init__(self,coordinator,entry,key,unit,knmi):
        super().__init__(coordinator)
        self.key = key
        self.source = "KNMI" if knmi else "Open-Meteo"
        prefix = "knmi_" if knmi else ""
        self._attr_unique_id = f"{entry.entry_id}_{prefix}{key}"
        self._attr_name = ("Zonsimulatie KNMI " if knmi else "Zonsimulatie ") + key
        self._attr_native_unit_of_measurement = unit

    @property
    def native_value(self):
        value = self.coordinator.data.get(self.key)
        return round(value,3) if value is not None else None

    @property
    def extra_state_attributes(self):
        if self.key == "vandaag":
            data = self.coordinator.data
            return {"uurvermogen_w":data["uren"],"bron":self.source,"modus":"Simulatie",**data["meta"]}
        return {}
