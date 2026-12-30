"""VitaPower dispatch. Only the Reader owns an inverter connection."""
import logging
from datetime import timedelta
from math import isfinite

from homeassistant.core import callback
from homeassistant.helpers.event import async_track_time_interval, async_track_state_change_event
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util
from .load_forecast import Household
from .shelly_meter import ShellyMeter
from . import solar_balance as pv

_LOG = logging.getLogger(__name__)
AUTO = "input_boolean.vitapower_automatisch"
ENABLED = "input_boolean.vitapower_ontladen_vrijgegeven"
MANUAL = "input_boolean.vitapower_ontlaadplanning"
CHARGE = "input_boolean.meterkast_vitapower_laadplanning_actief"
START = "input_datetime.vitapower_ontlaadstart"
END = "input_datetime.vitapower_ontlaadeinde"
MODE = "input_select.vitapower_ontlaadstand"
LAST = "input_datetime.vitapower_laatste_laadopdracht"
OLD = "input_number.vitapower_laatste_opdracht"
PRICE = "sensor.energieprijs"
COST = "sensor.gemiddelde_batterijkostprijs"
SOC = "sensor.batterijlading"
METER = "sensor.vitapower_shelly"
SETTINGS = "soc_min soc_max laden_w ontladen_w huis_pct minimum_w horizon_uur pauze_min voordeel_pct".split()
PREFIX = "input_select.vitapower_"
UNKNOWN = (None, "unknown", "unavailable")
HOUR = 3600


def number(value, default=None):
    try:
        x = float(value)
        return x if isfinite(x) else default
    except (ValueError, TypeError):
        return default


def timestamp(value):
    if isinstance(value, str):
        value = dt_util.parse_datetime(value)
    if hasattr(value, "timestamp"):
        if value.tzinfo is None:
            value = value.replace(tzinfo=dt_util.DEFAULT_TIME_ZONE)
        return int(value.timestamp())
    return int(number(value, 0))


def valid(c):
    return (10 <= c["soc_min"] < c["soc_max"] <= 100
            and 100 <= c["minimum_w"] <= min(c["laden_w"], c["ontladen_w"])
            and max(c["laden_w"], c["ontladen_w"]) <= 2000
            and 0 < c["huis_pct"] <= 100 and 5 <= c["pauze_min"] <= 30
            and 0 < c["horizon_uur"] <= 48 and 0 < c["voordeel_pct"] <= 100)


def slots_for(raw, t, horizon, start, end):
    """Reject missing, overlapping or malformed hourly records."""
    slots = []
    tail = 0
    for record in raw:
        if not hasattr(record, "get"):
            return [], 0
        a, z = timestamp(record.get("start")), timestamp(record.get("end"))
        if not a or z <= a:
            return [], 0
        tail = max(tail, z)
        if z <= t or a >= horizon:
            continue
        price = number(record.get("value"))
        if z - a != HOUR or price is None:
            return [], 0
        left = max(t, a)
        forced = max(0, min(z, end) - max(left, start))
        slots.append(dict(start=a, end=z, price=price, free=z-left-forced, forced=forced))
    slots.sort(key=lambda x: x["start"])
    if not slots or slots[0]["start"] > t or any(
            x["end"] != y["start"] for x, y in zip(slots, slots[1:])):
        return [], 0
    return slots, tail


def plan(t, c, data, old, raw):
    baseline = _plan(t, c, data, old, raw)
    solar = data.get("solar")
    if not solar:
        return baseline
    try:
        detail, credit = solar
        detail = detail.copy()
        alternative = baseline
        if credit and detail["status"] != "Uit":
            alternative = _plan(t, c, data, old, raw, credit)
        selected = alternative if detail["actief"] else baseline
        cap = data["cap"]
        soc = data["soc"]
        def goal(plan):
            if plan["extra"] is not None:
                return plan["goal"]
            return plan.get("solar_goal", c["soc_max"]) if plan["hours"] else None
        detail.update(doel_zonder=goal(baseline), doel_met=goal(alternative),
                      doel_actief=goal(selected), uren_zonder=baseline["hours"],
                      uren_met=alternative["hours"], vraag_zonder=baseline["demand"],
                      vraag_met=alternative["demand"])
        for key, scenario in (("net_zonder",baseline),("net_met",alternative)):
            # DC shortfall before the first window, converted to AC with estimated efficiency.
            if goal(scenario) is None or not 0 <= soc <= 100 or cap <= 0:
                detail[key] = None
                continue
            remaining = max(c["soc_min"],soc-100*scenario["demand"]/cap)
            detail[key] = round(max(0,goal(scenario)-remaining)*cap/90,3)
        return dict(selected, zonnebalans=detail)
    except Exception:
        _LOG.exception("Zonnebalans overgeslagen")
        return baseline


def _plan(t, c, data, old, raw, credit=None):
    """Rank the next hours, retaining used windows and manual discharge priority."""
    horizon = c["horizon_uur"] * HOUR
    pause = c["pauze_min"] * 60
    low, high = c["soc_min"], c["soc_max"]
    ms, me = data["window"]
    soc, cap, cost = data["soc"], data["cap"], data["cost"]
    limit = cost / .90 * (1 + c["voordeel_pct"] / 100) if cost is not None else None
    avg = number(old.get("avg"))
    if data["net"] is not None:
        load = min(c["ontladen_w"], max(0, data["house"] * c["huis_pct"] / 100))
        avg = round(avg * .967 + load * .033, 1) if avg is not None else load
    normal = avg / 900 if avg and avg >= c["minimum_w"] else 0
    slots, tail = slots_for(raw, t, t + horizon, ms, me)
    current = slots[0] if slots else None
    end = slots[-1]["end"] if slots else 0
    past = [x for x in old.get("past", []) if t-horizon <= x["start"] <= t-HOUR and x["end"] >= end]
    choices = [x for x in slots if x["free"] > 0] + past
    best = sorted(choices, key=lambda x: x["price"])[:2]
    hours = sorted(x["start"] for x in best if x["start"] + HOUR > t)
    regular = bool(current and current["start"] in hours)
    session = 0 < ms <= t < me
    wait = bool(old.get("wait_regular") or ((session or old.get("session_now")) and 0 <= soc <= low))
    if regular and not session:
        wait = False
    need, goal, extra = 0, 0, None
    if current and 0 <= soc <= 100 and cap > 0 and hours:
        available = max(0, cap * (soc-low) / 100)
        candidates, exhausted = [], False
        for x in slots:
            if x["start"] >= hours[0]:
                break
            slot_kw = normal
            forecast_w = data.get("forecast", {}).get(x["start"])
            if forecast_w is not None:
                forecast_w = max(0, forecast_w-(credit or {}).get(x["start"],0))
                # Profile is gross household AC. Respect inverter limit, share and efficiency.
                watts = min(c["ontladen_w"], forecast_w * c["huis_pct"] / 100)
                slot_kw = watts / 900 if watts >= c["minimum_w"] else 0
            kw = slot_kw if data["enabled"] and limit is not None and x["price"] >= limit else 0
            forced = c["ontladen_w"]/900 if data["full"] else slot_kw
            draw = (x["free"]*kw + x["forced"]*forced) / HOUR
            need += draw
            exhausted |= draw > 0 and need >= available
            if (not exhausted and x["free"] and not x["forced"]
                    and not (ms and x["end"] == ms and ms-t <= pause)):
                candidates.append(x)
        if not wait and not regular and not (ms and ms-pause <= t < me):
            if old.get("extra") == current["start"] and soc < old.get("goal", 0) and need > 0:
                extra, goal = current["start"], min(high, old["goal"])
            elif exhausted and candidates:
                extra = min(candidates, key=lambda x: x["price"])["start"]
                goal = round(min(high, low + 5 + need / cap * 100), 1)
    mode = "wachten"
    if current and not session:
        if regular and not (t < ms <= t + pause):
            mode = "laden"
            past.append(dict(start=current["start"], price=current["price"], end=tail))
        elif extra == current["start"] and soc < goal:
            mode = "laden"
        elif not wait and limit is not None and current["price"] >= limit:
            mode = "ontladen"
    sun = {}
    if credit and hours and extra is None:
        window = [x for x in slots if x["start"] >= hours[0]]
        sun["solar_goal"] = pv.regular_goal(t,c,data,window,limit,credit)
    return dict(**sun,mode=mode, price=current["price"] if current else None,
                until=current["end"] if current else 0, limit=limit,
                hours=([extra] if extra is not None else []) + hours,
                session_now=session, wait_regular=wait, extra=extra, goal=goal,
                demand=round(need, 3), avg=avg, past=past, horizon=int(min(end,t+horizon)))


def target(t, c, d, p):
    """Positive AC power discharges. Negative power charges."""
    if not valid(c):
        return 0, "Wachten op geldige instellingen"
    if d["net"] is None:
        return 0, "Geen actuele Shelly-meting"
    soc = d["soc"]
    if not 0 <= soc <= 100:
        return 0, "Geen actuele acculading"
    if not d["auto"]:
        return 0, "Automatische aansturing uit"
    if not d["ready"]:
        return 0, "Wachten op planning of handmatige laadregeling"
    mode = "ontladen" if d["planned"] else p["mode"] if t < p["until"] else "wachten"
    if mode in ("laden", "ontladen") and d.get("meter_age",0) > 3:
        return 0, "Wachten op verse Shelly-meting"
    if mode == "laden":
        if soc >= c["soc_max"] and c["soc_max"] < 100:
            return 0, "Bovengrens bereikt"
        bridge = p["extra"] is not None and p["extra"] <= t < p["extra"] + HOUR
        if bridge and soc >= p["goal"]:
            return 0, "Voldoende reserve tot de goedkope uren"
        solar_goal = p.get("solar_goal",c["soc_max"])
        if not bridge and solar_goal < 100 and soc >= solar_goal:
            return 0, f"Laaddoel met zon bereikt ({solar_goal}%)"
        power = -int(min(c["laden_w"], d["charge_limit"]))
        reason = (f"Bijladen tot {p['goal']}%" if bridge else
                  f"Goedkoop laaduur binnen {c['horizon_uur']} uur")
    elif mode == "ontladen" and (d["planned"] or d["enabled"]):
        if t - d["charged"] < c["pauze_min"] * 60:
            return 0, f"{c['pauze_min']} minuten wachten na laden"
        if soc <= c["soc_min"]:
            return 0, "Ondergrens bereikt"
        power = min(c["ontladen_w"], d["discharge_limit"])
        if d["planned"] and d["full"]:
            reason = "Gepland op vol vermogen met teruglevering"
        else:
            if d["net"] < 0:
                return 0, "Teruglevering gemeten"
            power = min(power, max(0, d["house"]) * c["huis_pct"] / 100)
            reason = f"{c['huis_pct']}% van de huisvraag na aftrek van zonnepanelen"
        power = int(power / 10) * 10
    else:
        if p["wait_regular"]:
            return 0, "Na handmatig ontladen wachten op goedkoop laaduur"
        if not p["until"]:
            return 0, "Wachten op volledige uurprijzen"
        if mode == "ontladen":
            return 0, "Dynamisch ontladen uit"
        return 0, "Wachten op een geschikt prijsuur"
    if abs(power) < c["minimum_w"]:
        return 0, "BMS-limiet of vraag onder het minimumvermogen"
    return power, reason

class Controller:
    """One loop per integration, with no pending queue of outdated setpoints."""

    def __init__(self, hass, send):
        self.hass = hass
        self.send = send
        self.store = Store(hass, 1, "vitapower_energy_manager.control")
        self.profile = None
        self.profile_warning = False
        self.solar_failed = False
        self.memory = {}
        self.signature = None
        self.previous = None
        self.renew = 0
        self.charged = 0
        self.manual_sent = None
        self.busy = False
        self.failed = False
        self.edited = False

    async def start(self):
        self.memory = await self.store.async_load() or {}
        self.profile = Household(self.hass)
        await self.profile.restore()
        self.shelly = ShellyMeter(self)
        self.shelly.start()
        async_track_state_change_event(self.hass, [START, END, MODE], self._edit)
        async_track_time_interval(self.hass, self.tick, timedelta(seconds=1))

    @callback
    def _edit(self, event):
        old = event.data.get("old_state")
        new = event.data.get("new_state")
        if (old and new and old.state not in UNKNOWN and new.state not in UNKNOWN
                and old.state != new.state and self.hass.states.is_state(MANUAL, "on")):
            self.edited = True

    def state(self, name):
        obj = self.hass.states.get(name)
        return obj.state if obj else None

    def attr(self, name, key, default=None):
        obj = self.hass.states.get(name)
        return obj.attributes.get(key, default) if obj else default

    def when(self, name):
        return number(self.attr(name, "timestamp"), 0) if self.state(name) not in UNKNOWN else 0

    def fresh(self, name, t, seconds):
        obj = self.hass.states.get(name)
        return (obj and obj.state not in UNKNOWN
                and 0 <= t - obj.last_reported.timestamp() <= seconds)

    def inputs(self, t, c):
        def measured(name, default):
            return number(self.state(name), default) if self.fresh(name, t, 30) else default
        ac = [number((self.attr(METER, f"em1:{i}") or {}).get("act_power")) for i in range(3)]
        limit = 7 if self.attr(METER,"interval_s") == 5 else 3
        if self.attr(METER,"bron") == "Shelly-reserve":
            limit = 3
        age = t - number(self.attr(METER,"meetmoment"), t)
        good = self.fresh(METER, t, limit) and 0 <= age <= limit and None not in ac
        ms, me = self.when(START), self.when(END)
        manual = self.state(MANUAL) == "on"
        ready = (self.state(CHARGE) == "off" and self.state(MANUAL) in ("on","off")
                 and (not manual or (0 < ms < me and self.state(MODE) in
                                      ("Vol vermogen", "Huisverbruik volgen"))))
        return dict(meter_age=age, auto=self.state(AUTO) == "on", ready=ready,
                    enabled=self.state(ENABLED) == "on", full=self.state(MODE) == "Vol vermogen",
                    window=(ms, me) if manual else (0, 0), planned=manual and ready and ms <= t < me,
                    soc=measured(SOC, -1), net=sum(ac) if good else None,
                    house=ac[1]+ac[2] if good else 0,
                    cap=number(self.state("sensor.batterijcapaciteit"), 0),
                    cost=number(self.state(COST)), charged=max(self.charged, self.when(LAST)),
                    charge_limit=max(0, measured("sensor.maximaal_laadvermogen_bms", 0)),
                    discharge_limit=max(0, measured("sensor.maximaal_ontlaadvermogen_bms", 0)))

    async def call(self, service, **args):
        domain, name = service.split(".")
        await self.hass.services.async_call(domain, name, args, blocking=True)

    async def manual_charge(self, t, c, d):
        """One manual 2-hour job. The original 5-minute start tolerance still applies."""
        if self.state(CHARGE) != "on" or self.state(AUTO) != "off" or d["net"] is None or d.get("meter_age",0)>3:
            return
        start = self.when("input_datetime.meterkast_vitapower_laadstart")
        if not start or t < start:
            return
        if start == self.manual_sent:
            await self.call("input_boolean.turn_off", entity_id=CHARGE)
            return
        if t > start + 300:
            title, message = "Laadplanning verlopen", "De starttijd is meer dan vijf minuten verstreken."
        elif valid(c) and (0 <= d["soc"] < c["soc_max"] or d["soc"] == c["soc_max"] == 100) and d["charge_limit"] >= c["minimum_w"]:
            watts = int(min(c["laden_w"], d["charge_limit"]))
            await self.call("vitapower_reader.charge_for", power_w=watts, duration_seconds=7200)
            self.manual_sent = start
            title, message = "Laden gestart", f"Laadopdracht van {watts} W voor maximaal twee uur."
        else:
            return
        await self.call("input_boolean.turn_off", entity_id=CHARGE)
        await self.call("persistent_notification.create", title="VitaPower " + title,
                        message=message, notification_id="vitapower_laadplanning")

    def household(self, t, c, d):
        if self.profile is None or not valid(c):
            return
        try:
            if self.fresh(METER, t, 3):
                counter = self.attr(METER, "em1data:1") or {}
                self.profile.sample(t, counter.get("total_act_energy"))
            avg = number(self.memory.get("avg"))
            previous = round(avg * 100 / c["huis_pct"]) if avg is not None else None
            fallback = max(0, d["house"]) if d["net"] is not None else previous
            profile = self.profile.update(t, c["horizon_uur"], fallback, previous)
            d["display_forecast"] = {row["ts"]:row["w"] for row in profile["rows"]}
            d["forecast"] = {row["ts"]:row["w"] for row in profile["rows"] if row["use"]}
            self.profile_warning = False
        except Exception:
            if not self.profile_warning:
                _LOG.exception("Huisprognose niet beschikbaar, terug naar lopend gemiddelde")
            self.profile_warning = True

    def decide(self, t, c, d):
        self.household(t, c, d)
        prices = self.hass.states.get(PRICE)
        updates = tuple(getattr(self.hass.states.get(root+"vandaag"), "last_updated", None)
                        for root in pv.PROVIDERS.values())
        signature = (int(t // 60), self.state(pv.MODE), self.state(pv.WP), updates,
                     tuple(d.get("forecast", {}).items()), tuple(c.values()), d["enabled"], d["cost"], d["cap"],
                     d["window"], d["planned"], d["full"], d["soc"] >= 0,
                     0 <= d["soc"] <= c["soc_min"], prices.last_updated if prices else None)
        if signature != self.signature:
            raw = []
            if prices and prices.state not in UNKNOWN:
                for key in ("raw_today", "raw_tomorrow"):
                    raw.extend(prices.attributes.get(key) or [])
            try:
                sources = pv.read_sources(self.hass.states, t, self.state(pv.WP))
                d["solar"] = pv.balance(t, c, d, sources, self.state(pv.WP), self.state(pv.MODE))
                self.solar_failed = False
            except Exception:
                if not self.solar_failed:
                    _LOG.exception("Geen zonnegegevens, terug naar huisprofiel")
                self.solar_failed = True
                d.pop("solar", None)
            self.memory = plan(t, c, d, self.memory, raw)
            details = self.memory.pop("zonnebalans", {"status": "Geen gegevens"})
            self.hass.bus.async_fire("vitapower_zonnebalans",dict(details=details))
            self.signature = signature
            self.store.async_delay_save(lambda: self.memory, 2)
        return target(t, c, d, self.memory)

    async def cycle(self, t):
        if self.previous is None:
            self.previous = int(number(self.state(OLD), 0))
            if not self.memory:
                old = "sensor.vitapower_prijsmodus"
                self.memory = dict(wait_regular=self.attr(old, "wacht_op_laadvenster", False),
                                   session_now=self.attr(old, "handmatig_bezig", False),
                                   past=self.attr(old, "gebruikte_uren") or [],
                                   avg=self.attr(old, "huisvraag_w"), extra=self.attr(old, "bijlaaduur"),
                                   goal=self.attr(old, "bijlaaddoel_pct") or 0)
        c = {key: int(number(self.state(PREFIX + key), 0)) for key in SETTINGS}
        d = self.inputs(t, c)
        ms, me = d["window"]
        empty = 0 < ms <= t < me and 0 <= d["soc"] <= c["soc_min"] and valid(c)
        if self.state(MANUAL) == "on" and (
                self.edited or 0 < me <= t or self.state(AUTO) == "off"
                or self.state(CHARGE) == "on" or empty):
            if empty:
                self.memory["wait_regular"] = True
            await self.call("input_boolean.turn_off", entity_id=MANUAL)
            d = self.inputs(t, c)
            self.signature = None
        self.edited = False
        power, reason = self.decide(t, c, d)
        self.hass.bus.async_fire("vitapower_python_update",
            dict(plan=self.memory, power=power, reason=reason, gepland=d["planned"], net=d["net"]))
        if power != self.previous or (power and t >= self.renew):
            await self.send(power, (self.memory, d["planned"]))
            self.renew = t + 15
            self.previous = power
            if power < 0:
                self.charged = t
                await self.call("input_datetime.set_datetime", entity_id=LAST, timestamp=t)
            await self.call("input_number.set_value", entity_id=OLD, value=power)
        if not d["auto"]:
            await self.manual_charge(t, c, d)

    async def tick(self, now):
        if self.busy or not self.hass.is_running:
            return
        self.busy = True
        try:
            await self.cycle(dt_util.utcnow().timestamp())
            self.failed = False
        except Exception:
            if not self.failed:
                _LOG.exception("VitaPower: regelcyclus mislukt")
            self.failed = True
            self.signature = None
            if self.previous:
                try:
                    await self.send(0, None)
                    self.previous = 0
                    await self.call("input_number.set_value", entity_id=OLD, value=0)
                except Exception:
                    # An unacknowledged automatic order expires in the inverter after 60 s.
                    self.renew = 0
        finally:
            self.busy = False
