"""Expose completed charge measurements in Home Assistant history."""

from datetime import datetime, timedelta
from math import isfinite

from homeassistant.components.sensor import SensorEntity
from homeassistant.const import PERCENTAGE
from homeassistant.core import callback
from homeassistant.components import persistent_notification
from homeassistant.helpers.storage import Store
from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.util import dt as dt_util

from .measurement import ChargeMeter, Sample


async def async_setup_entry(hass, entry, async_add_entities):
    """Add the session measurement sensor."""
    async_add_entities([ChargeLossSensor(entry.entry_id), DischargeLossSensor(entry.entry_id), ControlHealth(entry.entry_id)])


class ChargeLossSensor(RestoreEntity, SensorEntity):
    """Keep the most recent measurement and let Recorder retain earlier sessions."""

    _counter = "total_act_energy"
    _direction = 1
    _attr_name = "VitaPower laatste laadverlies"
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_should_poll = False
    _attr_icon = "mdi:battery-charging"

    def __init__(self, entry_id):
        self._attr_unique_id = f"{entry_id}_charge_loss"
        self._meter = ChargeMeter()
        self._result = {}
        self._history = []
        self._gap = None
        self._saved_at = 0
        self._track = {}

    async def async_added_to_hass(self):
        """Restore the last completed session and start reading the meters."""
        await super().async_added_to_hass()
        previous = await self.async_get_last_state()
        if previous:
            self._history = list(previous.attributes.get("sessies") or [])[:10]
            result = previous.attributes.get("laatste_meting")
            if isinstance(result, dict):
                self._result = result
                self._attr_native_value = result.get("verlies_pct")
            active = previous.attributes.get("actieve_meting")
            if isinstance(active, dict):
                try:
                    start = datetime.fromisoformat(active["begin"])
                    ac_wh = float(active["shelly_begin_wh"])
                except (KeyError, TypeError, ValueError):
                    pass
                else:
                    if start.tzinfo is not None and isfinite(ac_wh):
                        self._meter.start = Sample(start, ac_wh, 0, 0)
                        self._meter.confirmed = active.get("bevestigd", False)
                        self._meter.interrupted = True
                        self._gap = "Herstart tijdens sessie"
        self._store = Store(self.hass, 1, self._attr_unique_id + "_checkpoint")
        saved = await self._store.async_load()
        if saved:
            self._restore_checkpoint(saved)
        m = self._meter
        if m.start and "ac_wh" not in self._track:
            m.interrupted = True
            self._track = {}
            self._gap = "Meetmethode gewijzigd"
        if m.start and not self._track:
            self._track = {"issues": {}, "ac_wh": 0.0}
            if m.previous:
                self._track.update(AC=[m.previous.at.timestamp(),max(0.,m.previous.ac_power)],
                                   DC=[m.previous.at.timestamp(),max(0.,-m.previous.dc_power)])
            if m.interrupted or not m.previous:
                self._track.update(bad_AC=True, bad_DC=True)
                self._track["issues"][self._gap or "Onvolledige vorige meting"] = m.start.at.isoformat()
        if m.start and not m.end:
            self._track["issues"]["Herstart tijdens sessie"] = dt_util.as_local(dt_util.utcnow()).isoformat(timespec="seconds")
        self._attr_extra_state_attributes = self._attributes()
        self.async_on_remove(self.hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, self._save_stop))
        self.async_on_remove(
            async_track_time_interval(self.hass, self._record_sample, timedelta(seconds=1))
        )

    async def _save_stop(self, event):
        await self._store.async_save(self._checkpoint())

    def _checkpoint(self):
        def pack(sample):
            if sample:
                return [sample.at.isoformat(), sample.ac_wh, sample.ac_power, sample.dc_power]
            return None
        m = self._meter
        return dict(start=pack(m.start), previous=pack(m.previous), end=pack(m.end),
                    confirmed=m.confirmed, interrupted=m.interrupted, gap=self._gap,
                    dc_wh=m.dc_wh, end_dc_wh=m.end_dc_wh,
                    track=self._track, history=self._history[:10], result=self._result)

    def _restore_checkpoint(self, data):
        def unpack(raw):
            if not raw:
                return None
            value = Sample(datetime.fromisoformat(raw[0]), *map(float, raw[1:]))
            if value.at.tzinfo is None or not all(isfinite(x) for x in (value.ac_wh, value.ac_power, value.dc_power)):
                raise ValueError
            return value
        try:
            m = type(self._meter)()
            m.start = unpack(data["start"])
            m.previous = unpack(data["previous"])
            m.end = unpack(data["end"])
            m.dc_wh = float(data["dc_wh"])
            m.end_dc_wh = float(data["end_dc_wh"])
            if not all(isfinite(x) and x >= 0 for x in (m.dc_wh, m.end_dc_wh)):
                return
            m.confirmed = bool(data["confirmed"])
            m.interrupted = bool(data["interrupted"])
            history = list(data["history"])[:10]
            result = dict(data["result"])
        except (KeyError, TypeError, IndexError, ValueError):
            return
        self._meter, self._history, self._result = m, history, result
        self._attr_native_value = result.get("verlies_pct")
        self._gap = data.get("gap") if m.start else None
        self._track = data.get("track") or {}
        if m.start and not m.end and not self._track and (not m.previous or
                (dt_util.utcnow() - m.previous.at).total_seconds() > 15):
            m.interrupted = True
            self._gap = self._gap or "Herstart met meetgat"

    def _read_channels(self, now):
        """Read each channel independently. No I/O to the inverter."""
        errors = []
        def read(name, label, limit):
            state = self.hass.states.get("sensor." + name)
            if not state or state.state in ("unknown", "unavailable"):
                errors.append(label + " niet beschikbaar")
            elif not -1 <= (now - state.last_reported).total_seconds() <= limit:
                errors.append(label + f" ouder dan {limit} s")
            else:
                return state
        power = counter = dc = None
        ac = read("vitapower_shelly", "Shelly AC", 3)
        battery = read("batterijvermogen", "Accu DC", 30)
        if ac:
            a = ac.attributes
            try:
                if a.get("bron") not in ("MQTT", "HTTP"):
                    errors.append("Shelly AC zonder geldige bron")
                elif not -1 <= now.timestamp() - float(a["meetmoment"]) <= 3:
                    errors.append("Shelly AC meetmoment verouderd")
                else:
                    p = self._direction * float(a["em1:0"]["act_power"])
                    if isfinite(p):
                        power = p
                    else:
                        errors.append("Shelly AC vermogen ongeldig")
                    c = float(a["em1data:0"][self._counter])
                    if isfinite(c) and c >= 0:
                        counter = c
                    else:
                        errors.append("Shelly AC teller ongeldig")
            except (TypeError, ValueError, KeyError, OverflowError):
                errors.append("Shelly AC teller ongeldig" if power is not None else "Shelly AC gegevens ongeldig")
        if battery:
            try:
                d = -self._direction * float(battery.state)
                if not isfinite(d):
                    raise ValueError
                dc = max(0., d)
            except (TypeError, ValueError, OverflowError):
                errors.append("Accu DC vermogen ongeldig")
        return power, counter, dc, errors

    def _issue(self, reason):
        self._track["issues"].setdefault(reason, self._stamp)

    def _advance(self, ts, power, dc, errors):
        """Integrate signed AC and DC power independently on the same clock."""
        q, m = self._track, self._meter
        for reason in errors:
            self._issue(reason)
        for channel, value in (("AC", power), ("DC", dc)):
            if value is None:
                continue
            old = q.get(channel)
            q[channel] = [ts, value]
            if old is None:
                q["bad_"+channel] = True
                self._issue(channel + " beginmeting ontbreekt")
                continue
            seconds = ts - old[0]
            if seconds <= 0 or seconds > 15:
                q["bad_"+channel] = True
                self._issue(channel + (" meetgat > 15 s" if seconds > 0 else " tijdsprong"))
            elif seconds > 1.75:
                self._issue(channel + " korte onderbreking")
                q["gap_"+channel] = q.get("gap_"+channel, 0) + seconds
            if channel == "DC" and 0 < seconds <= 15:
                m.dc_wh += (old[1] + value) * seconds / 7200
            if channel == "AC" and 0 < seconds <= 15:
                q["ac_wh"] += (old[1] + value) * seconds / 7200
        m.interrupted = bool(q.get("bad_AC") or q.get("bad_DC"))
        self._gap = ", ".join(q["issues"]) or None

    def _complete(self):
        m, q = self._meter, self._track
        ac = q["ac_wh"]
        check = q.get("compare")
        delta = round(check-ac, 3) if check is not None and not q.get("bad_AC") else None
        dc = m.end_dc_wh
        charging = self._direction == 1
        duration = m.end.at.timestamp() - m.start.at.timestamp()
        loss = pct = None
        if m.interrupted or ac is None:
            quality = "Onvolledig"
        elif not (ac > 0 and dc > 0):
            quality = "Geen meetbare energie"
        elif (ac < dc if charging else dc < ac):
            quality = "DC hoger dan AC" if charging else "AC hoger dan DC"
        elif max(q.get("gap_AC",0), q.get("gap_DC",0)) > duration * .10:
            quality = "Te veel meetgaten"
        else:
            quality = "Schatting" if q["issues"] else "Geldig"
            loss = round(abs(ac-dc), 1)
            pct = round(100 * abs(ac-dc) / (ac if charging else dc), 2)
        result = {
            "begin": m.start.at.isoformat(timespec="seconds"),
            "einde": m.end.at.isoformat(timespec="seconds"),
            "shelly_begin_wh": None if q.get("no_start") else m.start.ac_wh,
            "shelly_einde_wh": m.end.ac_wh if m.end.ac_wh >= 0 else None,
            ("afgenomen_ac_kwh" if charging else "geleverd_ac_kwh"): round(ac/1000, 6) if not q.get("bad_AC") else None,
            ("geladen_dc_kwh" if charging else "ontladen_dc_kwh"): None if q.get("bad_DC") else round(dc/1000, 6),
            "methode": "Vermogen 1 s",
            "teller_wh": check, "teller_min_ac_wh": delta,
            "ac_wh": round(ac,3), "dc_wh": round(dc,3),
            "na_vol": self._top_data(),
            "verlies_wh": loss, "verlies_pct": pct, "meetkwaliteit": quality,
            "oorzaken": q["issues"], "interpolatie_dc_s": round(q.get("gap_DC",0),1),
            "overbrugd_ac_s": round(q.get("gap_AC",0),1),
        }
        if q.get("bad_DC") and q.get("DC"):
            result["gemeten_dc_deel_wh"] = round(dc, 2)
        self._result = result
        self._attr_native_value = pct
        m._reset_session()
        self._track = {}
        self._gap = None

    def _top(self, now, dc):
        """Track the taper from the first observed 100% within the charging session."""
        if self._direction != 1:
            return
        q = self._track
        if "full" not in q:
            soc = self.hass.states.get("sensor.batterijlading")
            if not soc or not 0 <= (now-soc.last_reported).total_seconds() <= 30:
                return
            try:
                if float(soc.state) != 100:
                    return
            except (TypeError, ValueError):
                return
            q["full"] = dict(start=self._stamp, ts=now.timestamp(),
                             base=self._meter.dc_wh, ac=q["ac_wh"], points=[], step=15)
        f = q["full"]
        elapsed = round(now.timestamp()-f["ts"])
        points = f["points"]
        if dc is not None and (not points or elapsed-points[-1][0] >= f["step"]):
            if len(points) >= 96:
                points[:] = points[::2]
                f["step"] *= 2
            points.append([elapsed, round(dc), round(self._meter.dc_wh-f["base"],2)])

    def _top_data(self):
        f = self._track.get("full")
        if not f:
            return None
        points = list(f["points"])
        if self._meter.end:
            end = [round(self._meter.end.at.timestamp()-f["ts"]),
                   round(max(0.,-self._meter.end.dc_power)), round(self._meter.dc_wh-f["base"],2)]
            if not points or end[0] > points[-1][0]:
                points.append(end)
        return dict(begin=f["start"], dc_wh=round(self._meter.dc_wh-f["base"],2),
                    ac_wh=round(self._track["ac_wh"]-f["ac"],2), curve=points,
                    onzeker=bool(self._track.get("issues")))

    @callback
    def _record_sample(self, now):
        m = self._meter
        old = m.status
        ts = now.timestamp()
        at = dt_util.as_local(now)
        self._stamp = at.isoformat(timespec="seconds")
        power, counter, dc, errors = self._read_channels(now)
        if power is not None:
            power = max(0.,power)
        if self._direction == 1 and (self._track.get("full") or m.confirmed):
            taper = dc is not None and dc > 5 and power is not None and power > 15
        else:
            taper = False
        active = taper or (power is not None and power > 75) or (dc is not None and dc > 50)
        both = power is not None and dc is not None
        sample = Sample(at, counter if counter is not None else -1., power or 0., -(dc or 0.))
        prev = m.previous
        if both:
            m.previous = sample
        if not m.start:
            if not active:
                return
            recent = prev and 0 < ts - prev.at.timestamp() <= 15
            m.start = prev if recent else sample
            self._track = {"issues": {}, "ac_wh": 0.0}
            if recent:
                self._track.update(AC=[prev.at.timestamp(),max(0.,prev.ac_power)],
                                   DC=[prev.at.timestamp(),max(0.,-prev.dc_power)])
            else:
                self._track.update(no_start=counter is None, bad_AC=True, bad_DC=True)
                self._issue("Geen actuele beginmeting")
        q = self._track
        if m.start.ac_wh < 0:
            q["no_start"] = True
        if counter is not None:
            if counter < q.get("last_counter", m.start.ac_wh):
                q["reset"] = True
            q["last_counter"] = counter
        errors = [e for e in errors if "teller" not in e]
        if m.end and not active:
            if not both or ts - m.end.at.timestamp() < 60:
                return
            if counter is not None and not q.get("reset") and not q.get("no_start"):
                q["compare"] = round(counter-m.start.ac_wh,3)
            self._complete()
        else:
            if m.end and prev and prev.idle and 0 < ts-prev.at.timestamp() <= 3:
                self._track.update(AC=[prev.at.timestamp(),max(0.,prev.ac_power)], DC=[prev.at.timestamp(),0.])
            m.end = None
            if m.start is not sample:
                self._advance(ts, power, dc, errors)
            else:
                if power is not None:
                    self._track["AC"] = [ts,power]
                if dc is not None:
                    self._track["DC"] = [ts,dc]
                for reason in errors:
                    self._issue(reason)
                m.interrupted = True
                self._gap = ", ".join(self._track["issues"])
            self._top(now, dc)
            if both and power > 75 and dc > 50:
                m.confirmed = True
            if not m.confirmed and ((both and not active) or ts - m.start.at.timestamp() > 20):
                m._reset_session()
                self._track = {}
                self._gap = None
            elif m.confirmed and both and not active:
                m.end = sample
                m.end_dc_wh = m.dc_wh
        if old == m.status and ts - self._saved_at < 30:
            return
        self._saved_at = ts
        self._attr_extra_state_attributes = self._attributes()
        self._store.async_delay_save(self._checkpoint, 1)
        self.async_write_ha_state()

    def _attributes(self):
        """Record the AC reading immediately at session start and at its end."""
        start = self._meter.start
        end = self._meter.end
        active = None
        if start is not None:
            active = {
                "begin": start.at.isoformat(timespec="seconds"),
                "shelly_begin_wh": start.ac_wh,
                "bevestigd": self._meter.confirmed,
                "gemeten_dc_wh": round(self._meter.dc_wh, 2),
                "meetgat": self._gap,
                "gedeeltelijk": self._meter.interrupted,
                "gemeten_ac_wh": round(self._track["ac_wh"],2),
                "na_vol": self._top_data(),
            }
            if end is not None:
                active["einde"] = end.at.isoformat(timespec="seconds")
                active["shelly_einde_wh"] = end.ac_wh
        if self._result and (not self._history or self._history[0] != self._result):
            self._history = [self._result, *self._history[:9]]
        return {
            "sessies": self._history,
            "laatste_vol": next((row["na_vol"] for row in self._history if row.get("na_vol")), None),
            "status": self._meter.status,
            "actieve_meting": active,
            "laatste_meting": self._result,
        }

class DischargeMeter(ChargeMeter):
    """Reuse the session detector with reversed signs and the AC return counter."""

    @property
    def status(self):
        return {"Laden": "Ontladen", "Wachten op laden": "Wachten op ontladen"}.get(
            super().status, super().status
        )

class DischargeLossSensor(ChargeLossSensor):
    _attr_name = "VitaPower laatste ontlaadverlies"
    _attr_icon = "mdi:battery-minus"
    _counter = "total_act_ret_energy"
    _direction = -1

    def __init__(self, entry_id):
        super().__init__(entry_id)
        self._attr_unique_id = f"{entry_id}_discharge_loss"
        self._meter = DischargeMeter()


def feedback_issue(target, actual):
    """Compare AC demand to the signed battery channel, allowing for idle losses."""
    if abs(target) < 100:
        return None
    if abs(actual) < 30:
        return "Geen vermogensreactie"
    if target * actual < 0:
        return "Verkeerde vermogensrichting"
    if abs(target - actual) > max(100, abs(target) * 0.30):
        return "Vermogen wijkt af"
    return None


class ControlHealth(SensorEntity):
    _attr_name = "VitaPower regelstatus"
    _attr_icon = "mdi:heart-pulse"
    _attr_should_poll = False

    def __init__(self, entry_id):
        self._attr_unique_id = entry_id + "_control_health"
        self._since = None
        self._alert = None

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.async_on_remove(async_track_time_interval(self.hass, self._tick, timedelta(seconds=2)))
        self._tick(dt_util.utcnow())

    @callback
    def _tick(self, now):
        states = self.hass.states
        readers = self.hass.data.get("vitapower_reader", {})
        reader = next(iter(readers.values()), None)
        last = getattr(reader, "last_command", None)
        error = getattr(reader, "last_error", None)
        def age(time):
            return max(0, int((now - time).total_seconds()))
        def fresh(name, seconds):
            obj = states.get("sensor." + name)
            if obj and obj.state not in ("unknown", "unavailable") and age(obj.last_reported) <= seconds:
                return obj
            return None
        def number(val):
            try:
                value = float(val)
                return int(round(value)) if isfinite(value) else None
            except (TypeError, ValueError):
                return None
        meter = fresh("vitapower_shelly", 7)
        if meter:
            attrs = meter.attributes
            limit = 3
            if not 0 <= now.timestamp()-attrs.get("meetmoment",0) <= limit:
                meter = None
        ac = number((meter.attributes.get("em1:0") or {}).get("act_power")) if meter else None
        measured = -ac if ac is not None else None
        auto = states.is_state("input_boolean.vitapower_automatisch", "on")
        target = fresh("vitapower_doelvermogen", 5)
        active = last and age(last[0]) < last[2]
        command = last[1] if active else 0
        demand = (number(target.state) if target else None) if auto else command
        problem = None
        if len(readers) != 1 or not reader.last_update_success:
            problem = "Reader niet beschikbaar"
        elif not fresh("batterijlading", 30):
            problem = "Geen actuele SOC"
        elif measured is None:
            problem = "Geen actuele Shelly-meting"
        elif demand is None:
            problem = "Geen actueel doelvermogen"
        elif error and age(error[0]) <= 60:
            problem = "Opdracht mislukt"
        elif demand and not fresh("maximaal_ontlaadvermogen_bms" if demand > 0 else "maximaal_laadvermogen_bms", 30):
            problem = "Geen actuele BMS-limiet"
        elif demand and command * demand <= 0:
            problem = "Geen passende opdracht"
        elif demand:
            problem = feedback_issue(demand, measured)
        elif auto and abs(measured) > 100:
            problem = "Vermogen bij nuldoel"
        if problem:
            if self._since is None:
                self._since = now
        else:
            self._since = None
        alarm = bool(problem and age(self._since) >= 30)
        if alarm and not self._alert:
            persistent_notification.async_create(
                self.hass, f"{problem}. Doel {demand} W, opdracht {command} W, gemeten {measured} W. Controleer het tabblad Diagnose.",
                title="VitaPower • afwijking gedurende 30 seconden",
                notification_id="vitapower_feedback")
            self._alert = problem
        elif not problem and self._alert:
            persistent_notification.async_dismiss(self.hass, "vitapower_feedback")
            self._alert = None
        status = problem or ("Ontladen" if demand > 0 else "Laden" if demand < 0 else "Stand-by")
        self._attr_native_value = status
        self._attr_extra_state_attributes = {
            "doel_w": demand, "opdracht_w": last[1] if last else None,
            "opdracht_tijd": last[0].isoformat() if last else None,
            "gemeten_w": measured, "alarm": alarm,
            "afwijking_s": age(self._since) if self._since else 0,
            "reden": target.attributes.get("reden") if auto and target else "Handbediening" if not auto else None,
            "reader_aantal": len(readers),
            "laatste_fout": error[1] if error else None,
        }
        self.async_write_ha_state()
