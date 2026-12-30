"""Local Shelly telemetry. Never opens a connection to the battery."""
import asyncio
from datetime import timedelta
from time import time
from math import isfinite
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_track_time_interval, async_track_state_change_event
from homeassistant.util import dt as dt_util

METER = "sensor.vitapower_shelly"
INPUT = "sensor.vitapower_mqtt_ingang"
# Optional local fallback. Do not commit the site-specific URL.
try:
    from .local_settings import SHELLY_URL as URL
except ModuleNotFoundError:
    URL = None
KEYS = ("id","act_power","voltage","current","aprt_power","pf","freq")
TOTALS = ("total_act_energy","total_act_ret_energy")


def unpack(rows):
    if not isinstance(rows,(list,tuple)) or len(rows)!=3:
        raise ValueError("channels")
    result={}
    for i,r in enumerate(rows):
        if not isinstance(r,(list,tuple)) or len(r)!=9 or r[0]!=i:
            raise ValueError("channel id")
        if not all(type(v) in (float,int) and isfinite(v) for v in r):
            raise ValueError("number")
        if abs(r[1])>50000 or not 0<=r[2]<=320 or min(r[3],r[4],r[7],r[8])<0:
            raise ValueError("range")
        result[f"em1:{i}"]=dict(zip(KEYS,r))
        result[f"em1data:{i}"]=dict(id=i,**dict(zip(TOTALS,r[7:])))
    return result


def decode(raw):
    rows=[]
    for i in range(3):
        part=raw[f"em1:{i}"]
        counters=raw[f"em1data:{i}"]
        if part.get("errors") or counters["id"]!=i:
            raise ValueError("channel")
        rows.append([part[k] for k in KEYS]+[counters[k] for k in TOTALS])
    return unpack(rows)


class ShellyMeter:
    def __init__(self,controller):
        self.hass=controller.hass
        self.last=self.last_http=self.request=self.seq=self.ts=self.up=0
        self.count=self.missing=self.invalid=self.errors=self.polls=self.gaps=0
        self.busy=False
        self.source=None

    def start(self):
        async_track_state_change_event(self.hass,[INPUT],self.receive)
        async_track_time_interval(self.hass,self.tick,timedelta(seconds=1))

    @callback
    def receive(self,event):
        obj=event.data.get("new_state")
        if not obj or obj.state in ("unknown","unavailable") or obj.attributes.get("restored"):
            return
        a=obj.attributes
        now=time()
        try:
            seq,ts,up=a["seq"],a["ts"],a["up"]
            if not all(type(v) is int and v>=0 for v in (ts,seq,up)) or a["v"]!=1:
                raise ValueError("metadata")
            if str(seq)!=obj.state or not -1<=now-ts<3 or ts<self.ts:
                raise ValueError("stale")
            if seq==self.seq and ts==self.ts:
                return
            if seq<=self.seq and not (ts>self.ts and (up<self.up or seq<=3 or ts-self.ts>=3)):
                raise ValueError("order")
            data=unpack(a["ch"])
        except (TypeError,KeyError,ValueError,OverflowError):
            self.invalid+=1
            return
        if self.last:
            self.missing+=max(0,seq-self.seq-1)
            if now-self.last>3 or ts-self.ts>3:
                self.gaps+=1
        self.last,self.seq,self.ts,self.up=now,seq,ts,up
        self.count+=1
        self.publish("MQTT",data,min(now,ts+1))

    @callback
    def publish(self,source,data,stamp):
        self.source=source
        data.update(bron=source,interval_s=1,meetmoment=stamp,laatste_mqtt=self.last,
                    berichten=self.count,volgnummer=self.seq,gemist=self.missing,
                    onderbrekingen=self.gaps,afgekeurd=self.invalid,opvragen=self.polls,
                    fouten=self.errors,laatste_http=self.last_http,
                    friendly_name="VitaPower Shelly",icon="mdi:meter-electric")
        self.hass.states.async_set(METER,dt_util.now().strftime("%H:%M:%S") if stamp else "unavailable",data)

    async def fetch(self):
        async with asyncio.timeout(2):
            async with async_get_clientsession(self.hass).get(URL,allow_redirects=False) as resp:
                resp.raise_for_status()
                return decode(await resp.json(content_type=None))

    async def tick(self,when):
        now=time()
        if self.busy or not self.hass.is_running or 0<=now-self.last<2.8:
            return
        if self.source=="MQTT" or (self.source=="HTTP" and now-self.last_http>=3):
            self.publish("Geen actuele meting",{},0)
        if not URL or now-self.request<.85:
            return
        self.request=now
        self.busy=True
        self.polls+=1
        start_count=self.count
        try:
            data=await self.fetch()
        except Exception:
            self.errors+=1
            if self.count==start_count:
                self.publish("Geen actuele meting",{},0)
        else:
            if self.count==start_count:
                self.last_http=time()
                if 0<=self.last_http-now<2.5:
                    self.publish("HTTP",data,now)
        finally:
            self.busy=False
