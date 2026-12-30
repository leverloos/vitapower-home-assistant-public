"""Conservative hourly solar credit. No network, writes or Modbus client."""
from datetime import datetime
from math import isfinite, ceil
from zoneinfo import ZoneInfo

H = 3600
TZ = ZoneInfo("Europe/Amsterdam")
WP = "sensor.zonsimulatie_wp"
MODE = "input_select.vitapower_zonregeling"
PROVIDERS = {"KNMI":"sensor.zonsimulatie_knmi_", "Open-Meteo":"sensor.zonsimulatie_"}


def positive(value):
    try:
        n = float(value)
        return n if isfinite(n) and n >= 0 else None
    except (TypeError, ValueError):
        return None


def stamp(v):
    if isinstance(v, str) and not v.isdecimal():
        try:
            v = datetime.fromisoformat(v)
        except ValueError:
            return 0
    if isinstance(v, datetime):
        if not v.tzinfo:
            first = v.replace(tzinfo=TZ, fold=0)
            second = v.replace(tzinfo=TZ, fold=1)
            if first.utcoffset() != second.utcoffset():
                return 0
            v = first
        return int(v.timestamp())
    n = positive(v) or 0
    return int(n/1000 if n > 1e11 else n)


def first(row, keys):
    return next((row[k] for k in keys if k in row), None)


def hourly(attrs):
    """Only hourly watts or Wh over a full hour. Never distribute daily totals."""
    raw = first(attrs, ("uurvermogen_w","uren","hourly","hourly_w","hours","forecast","uurwaarden","vermogen_per_uur","wh_per_hour"))
    if isinstance(raw,dict):
        raw = [{"ts":k,"w":v} for k,v in raw.items()]
    if not isinstance(raw,(list,tuple)):
        return {}
    result = {}
    for item in raw:
        if not isinstance(item,dict):
            continue
        ts = stamp(first(item, ("ts","time","datetime","start","tijd","uur")))
        w = positive(first(item, ("w","watts","vermogen_w","power_w","pv_w","wh")))
        if w is None or ts <= 0 or ts % H or item.get("unit","W") not in ("W","Wh"):
            continue
        if "end" in item and stamp(item["end"]) != ts+H:
            continue
        result[ts] = min(w,result.get(ts,w))
    return result


def read_sources(states, t, wp=0):
    sources = {}
    for label, root in PROVIDERS.items():
        values = {}
        for day in ("vandaag","morgen"):
            obj = states.get(root+day)
            if not obj or obj.state == "unavailable":
                continue
            attrs = obj.attributes
            # A cached reference forecast must never be applied to a newly configured roof.
            if positive(wp) and attrs.get("referentie") is not False:
                continue
            if attrs.get("restored"):
                continue
            date = first(attrs, ("model_run","modeltijd","run_time","fetched_at","opgehaald","updated_at","last_update"))
            updated = stamp(date) if date is not None else obj.last_updated.timestamp()
            if not -300 <= t-updated <= (12 if label=="KNMI" else 6)*H:
                continue
            if "opgehaald" in attrs and not -300 <= t-stamp(attrs["opgehaald"]) <= 6*H:
                continue
            for ts,w in hourly(attrs).items():
                if ts+H > t and ts < t+48*H:
                    values[ts] = min(values.get(ts,w),w)
        if values:
            sources[label] = values
    return sources


def balance(t,c,d,sources,wp,mode):
    """Offset only coincident household use. Never assume a PV surplus reaches the battery."""
    roof = positive(wp) or 0
    live = mode=="Actief" and roof>0
    rows, credit = [], {}
    direct = surplus = home = solar = 0
    horizon = t + c["horizon_uur"]*H
    trusted = d.get("forecast",{})
    for ts, watts in sorted(d.get("display_forecast",trusted).items()):
        demand = positive(watts)
        duration = min(ts+H,horizon)-max(t,ts)
        if demand is None or duration<=0:
            continue
        v = [p[ts] for p in sources.values() if ts in p and 0 <= p[ts] <= 1.25*(roof or 1000)]
        conservative = min(v)*(.8 if len(v)>1 else .6) if v else 0
        used = min(conservative,demand)
        if used > 0 and ts in trusted:
            credit[ts] = used
        weight = duration/H/1000
        direct += used*weight
        home += demand*weight
        solar += conservative*weight
        surplus += (conservative-used)*weight
        rows.append(dict(ts=ts,huis=round(demand),zon=round(conservative) if v else None,
                         netto=round(demand-used),bronnen=len(v)))
    if mode=="Uit":
        reason="Uit"
    elif not sources:
        reason="Geen actuele uurprognose"
    elif not rows:
        reason="Geen bruikbaar huisprofiel"
    elif not any(row["bronnen"] for row in rows):
        reason="Geen overlappende zonuren"
    elif not roof:
        reason="Referentiedak · simulatie"
    elif not trusted:
        reason="Simulatie · huisprofiel in evaluatie"
    elif not live:
        reason="Simulatie"
    else:
        reason="Actief"
    return dict(status=reason,actief=reason=="Actief",bron=list(sources),uren=rows,
                dekking=sum(bool(row["bronnen"]) for row in rows),profieluren=len(trusted),
                huis_kwh=round(home,3),zon_kwh=round(solar,3),direct_kwh=round(direct,3),
                overschot_kwh=round(surplus,3),netto_kwh=round(home-direct,3)), credit


def regular_goal(t, c, data, slots, limit, credit):
    """Only reduce a normal grid charge for avoided discharge over confirmed expensive hours."""
    cap = data["cap"]
    low, high = c["soc_min"], c["soc_max"]
    start, end = data["window"]
    if not credit or not data["enabled"] or cap <= 0 or limit is None or not slots:
        return high
    if (start and end>t and start<slots[-1]["end"]) or slots[0]["price"] <= 0:
        return high
    need = saving = 0
    def battery(w):
        wanted = min(c["ontladen_w"], max(0,w)*c["huis_pct"]/100)
        return wanted/900 if wanted>=c["minimum_w"] else 0
    for x in slots[1:]:
        if x["price"] < limit:
            continue
        ts = x["start"]
        gross = data.get("forecast",{}).get(ts)
        if gross is None:
            return high
        after = battery(gross-credit.get(ts,0))
        fraction = max(0,min(x["end"],t+c["horizon_uur"]*H)-ts)/H
        need += after*fraction
        saving += (battery(gross)-after)*fraction
    return min(high,ceil(max(low+5+100*need/cap,high-100*saving/cap)))
