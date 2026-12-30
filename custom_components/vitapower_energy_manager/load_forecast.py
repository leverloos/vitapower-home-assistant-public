"""Local household demand. No control actions or external network clients."""
import logging
from datetime import datetime, timezone
from math import isfinite
from statistics import median

from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

_LOG = logging.getLogger(__name__)
H = 3600
SOURCE = "sensor.geschat_huisverbruik"
METER_ID = "sensor.shelly_3em_live"


def local_hour(ts):
    dt = dt_util.as_local(datetime.fromtimestamp(ts, timezone.utc))
    return dt.hour, dt.weekday() >= 5


def reading(value):
    try:
        v = float(value)
        return v if isfinite(v) and v >= 0 else None
    except (TypeError, ValueError):
        return None


def predict(records, now, hours, fallback):
    """Use only completed hours. Prefer directly metered values and comparable days."""
    by_hour = {}
    recent = []
    for ts in sorted(records, reverse=True):
        if not now - 28*24*H <= ts < now:
            continue
        watts, source = records[ts]
        hour, weekend = local_hour(ts)
        by_hour.setdefault(hour, []).append((watts, weekend, source))
        if ts >= now - 6*H:
            recent.append(watts)
    base = median(recent) if recent else fallback
    result = []
    for i in range(hours):
        ts = now + i*H
        hour, weekend = local_hour(ts)
        group = by_hour.get(hour, [])
        direct = [row for row in group if row[2] == "B"]
        if len(direct) >= 3:
            group = direct
        same = [row for row in group if row[1] == weekend]
        if len(same) >= 3:
            group = same
        samples = [v for v, _, _ in group[:14]]
        n = len(samples)
        weight = min(0.9, n / (n + 1))
        if not samples:
            value = base
        elif base is None:
            value = median(samples)
        else:
            value = weight * median(samples) + (1-weight) * base
        result.append(dict(ts=ts, w=round(value) if value is not None else None, n=n))
    return result


def compare(records):
    """Rolling-origin hourly validation against the last six completed hours."""
    errors, naive = [], []
    for ts in sorted(records)[-168:]:
        prev = [records[k][0] for k in range(ts-6*H, ts, H) if k in records]
        if len(prev) < 3:
            continue
        row = predict(records, ts, 1, None)[0]
        if row["n"] < 3:
            continue
        errors.append(abs(records[ts][0]-row["w"]))
        naive.append(abs(records[ts][0]-sum(prev)/len(prev)))
    return dict(count=len(errors), mae=round(sum(errors)/len(errors)) if errors else None,
                baseline=round(sum(naive)/len(naive)) if naive else None)


class Household:
    def __init__(self, hass):
        self.hass = hass
        self.store = Store(hass, 1, "vitapower_energy_manager.household")
        self.records = {}
        self.anchor = None
        self.last = None
        self.cache = {}
        self.check = dict(count=0, mae=None, baseline=None)
        self.changed = True
        self.pending = False
        self.seeded = False
        self.next_try = 0
        self.last_run = None
        self.held = {}
        self.errors = {}

    def snapshot(self):
        return dict(records={str(k): v for k,v in self.records.items()},
                    anchor=self.anchor, held=self.held,
                    errors={str(k): v for k,v in self.errors.items()})

    async def restore(self):
        try:
            raw = await self.store.async_load() or {}
            self.records = {int(k):v for k,v in raw.get("records",{}).items()
                            if len(v)==2 and reading(v[0]) is not None}
            self.errors = {int(k):v for k,v in raw.get("errors",{}).items()}
            self.anchor = raw.get("anchor")
            self.held = raw.get("held", {})
        except Exception:
            _LOG.exception("Huisprofiel niet hersteld, opnieuw opbouwen")

    def sample(self, t, counter):
        """Use two actual meter readings around consecutive hour boundaries."""
        wh = reading(counter)
        if wh is None:
            return
        hour = int(t // H)*H
        if self.last and (wh < self.last[1] or t <= self.last[0]):
            self.anchor = None
            self.store.async_delay_save(self.snapshot, 2)
        self.last = (t, wh)
        if t - hour > 30 or (self.anchor and self.anchor[0] == hour):
            return
        if self.anchor:
            prior, time, start = self.anchor
            if hour - prior == H and wh >= start and H-30 <= t-time <= H+30:
                amount = round((wh-start)*H/(t-time), 1)
                self.records[prior] = [amount, "B"]
                if self.held.get("ts") == prior:
                    self.errors[prior] = [abs(amount-self.held["pred"]), abs(amount-self.held["avg"])]
        self.anchor = [hour,t,wh]
        self.changed = True
        self.store.async_delay_save(self.snapshot, 2)

    async def refresh(self, hour):
        try:
            if (not self.seeded or hour-H not in self.records) and self.hass.services.has_service("recorder", "get_statistics"):
                request = dict(statistic_ids=[SOURCE], period="hour", types=["mean"],
                               start_time=datetime.fromtimestamp(hour-28*24*H,timezone.utc).isoformat(),
                               end_time=datetime.fromtimestamp(hour,timezone.utc).isoformat())
                response = await self.hass.services.async_call(
                    "recorder","get_statistics",request,blocking=True,return_response=True)
                payload = response.get("statistics",response)
                for row in payload.get(SOURCE, []):
                    when = row.get("start")
                    if isinstance(when,str):
                        when = dt_util.parse_datetime(when)
                    if isinstance(when,datetime):
                        when = when.timestamp()
                    if not isinstance(when,(float,int)):
                        continue
                    ts = int(when/1000 if when>1e11 else when)
                    value = reading(row.get("mean"))
                    if value is not None and ts%H == 0 and hour-28*24*H <= ts < hour:
                        self.records.setdefault(ts,[round(value,1),"P1"])
                self.seeded = bool(self.records)
        except Exception:
            _LOG.warning("Historische huisvraag niet beschikbaar, lokale meting blijft actief",exc_info=True)
        finally:
            try:
                self.check = await self.hass.async_add_executor_job(compare, self.records.copy())
                self.changed = True
                self.store.async_delay_save(self.snapshot, 2)
            finally:
                self.pending = False

    def update(self, t, horizon, base, old_avg):
        hour = int(t//H)*H
        if self.last_run != hour:
            self.changed = True
            self.last_run = hour
            for values in (self.records,self.errors):
                for key in list(values):
                    if not hour-28*24*H <= key < hour:
                        del values[key]
            self.next_try = 0
        if not self.pending and t >= self.next_try:
            self.pending = True
            self.next_try = hour+H if self.seeded else t+900
            self.hass.async_create_task(self.refresh(hour))
        if not self.changed and len(self.cache.get("rows",[])) == horizon+1 and self.cache.get("stamp")==int(t//300):
            return self.cache
        rows = predict(self.records, hour, horizon+1, base)
        n = len(self.errors)
        live = [round(sum(pair[k] for pair in self.errors.values())/n) if n else None for k in (0,1)]
        passed = (live[0] < live[1] if n >= 24 else
                  self.check["count"] >= 24 and self.check["mae"] < self.check["baseline"])
        for row in rows:
            row["use"] = bool(passed and row["n"] >= 3)
        if t-hour < 60 and rows[0]["n"] >= 3 and old_avg is not None and self.held.get("ts") != hour:
            self.held = dict(ts=hour,pred=rows[0]["w"],avg=old_avg)
            self.store.async_delay_save(self.snapshot, 2)
        self.cache = dict(rows=rows, stamp=int(t//300), count=len(self.records),
                          direct=sum(x[1]=="B" for x in self.records.values()), check=self.check,
                          live_n=n, live=live, used=sum(x["use"] for x in rows))
        self.changed = False
        self.hass.bus.async_fire("vitapower_huisprognose",self.cache.copy())
        return self.cache
