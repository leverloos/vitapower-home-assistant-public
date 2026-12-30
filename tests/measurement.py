from datetime import datetime,timedelta,timezone
from math import isfinite
from types import SimpleNamespace as N
import json,yaml,jinja2
class RestoreEntity:pass
class SensorEntity:pass
PERCENTAGE='%'
callback=lambda x:x
dt_util=N(as_local=lambda x:x)
exec(open('custom_components/vitapower_diagnostics/measurement.py').read())
s=open('custom_components/vitapower_diagnostics/sensor.py').read()
exec(s[s.index('class ChargeLossSensor'):s.index('def feedback_issue')])
def run(cls,fail='',duration=0,watts=360):
 a=cls('id')
 states={}
 def setup(a):
  a.async_write_ha_state=lambda:None
  a.hass=N(states=states)
  a._store=N(async_delay_save=lambda *x:None)
 setup(a)
 for i in range(0,304):
  now=datetime(2026,12,24,tzinfo=timezone.utc)+timedelta(seconds=i)
  on=0<i<=240
  missing=80<=i<80+duration
  c=(min(240,i)//60)*5 if fail!='flat' else 0
  if fail=='reset' and missing:c=0
  states['sensor.vitapower_shelly']=N(last_reported=now,state='unavailable' if missing and fail in ('AC','both') else 'ok',attributes={'bron':'MQTT','meetmoment':now.timestamp(),'em1:0':{'act_power':a._direction*on*300},'em1data:0':{a._counter:c}})
  states['sensor.batterijlading']=N(state='100' if i>=120 else '99',last_reported=now)
  states['sensor.batterijvermogen']=N(last_reported=now-timedelta(seconds=31 if missing and fail in ('DC','both') else 0),state=-a._direction*watts*on)
  if i==84:
   b=cls('id')
   b._restore_checkpoint(json.loads(json.dumps(a._checkpoint())))
   setup(b)
   a=b
  a._record_sample(now)
 assert len(a._history)==1
 return a._result
env=jinja2.Environment(undefined=jinja2.StrictUndefined)
env.filters['timestamp_custom']=lambda x,y:x
env.globals.update(as_timestamp=lambda s:s)
cards=yaml.safe_load(open('config/dashboard.yaml'))['views'][0]['sections']
for cls,dc,ac,watts in [(ChargeLossSensor,'geladen_dc_kwh','afgenomen_ac_kwh',240),(DischargeLossSensor,'ontladen_dc_kwh','geleverd_ac_kwh',360)]:
 rows=[]
 for fail,duration,quality in [('',0,'Geldig'),('AC',2,'Schatting'),('DC',12,'Schatting'),('both',6,'Schatting'),('AC',15,'Onvolledig'),('DC',16,'Onvolledig'),('reset',2,'Geldig')]:
  r=run(cls,fail,duration,watts)
  assert r['meetkwaliteit']==quality,r
  assert (r['verlies_pct'] is None)==(quality=='Onvolledig')
  if fail=='DC' and duration==16:assert r[dc] is None and r['gemeten_dc_deel_wh']>0
  else:assert r[dc]==round(watts/15000,4),r
  if fail=='reset':assert r['teller_wh'] is None and r[ac]==.02
  elif fail=='AC' and duration==15:assert r[ac] is None
  else:assert r[ac]==.02
  rows.append(r)
 assert run(cls,watts=600-watts)['verlies_pct'] is None
 tpl=next(c['content'] for g in cards for c in g['cards'] if 'r.get(\''+dc in c.get('content',''))
 for data in [{},{'sessies':rows,'actieve_meting':{'gemeten_dc_wh':42}}]:
  result=env.from_string(tpl).render(state_attr=lambda e,k:data.get(k))
  if data:assert 'Wh' in result and '≈' in result and 'WH' not in result and 'Onvolledig' in result
 print(cls.__name__, '8 tests en 2 kaartweergaven OK')
for cls in (ChargeLossSensor,DischargeLossSensor):
 for interval in (15,15.01):
  a=cls('id')
  a._track={'ac_wh':10,'issues':{},'AC':[0,0],'DC':[0,120]}
  a._stamp='test'
  a._advance(interval,20,360,[])
  assert a._meter.interrupted==(interval>15)
  assert a._meter.dc_wh==(1 if interval==15 else 0)
 for frac in [10,10.01]:
  a=cls('id')
  a._track={'ac_wh':10,'issues':{'DC':'test'},'gap_DC':frac}
  a._meter.start=Sample(datetime.fromtimestamp(0,timezone.utc),0,0,0)
  a._meter.end=Sample(datetime.fromtimestamp(100,timezone.utc),10,0,0)
  a._meter.end_dc_wh=10-a._direction
  a._complete()
  assert (a._result['verlies_pct'] is None)==(frac>10)
print('Boundary checks OK')
for cls,watts in [(ChargeLossSensor,240),(DischargeLossSensor,360)]:
 r=run(cls,'flat',watts=watts)
 assert r['ac_wh']==20 and r['teller_min_ac_wh']==-20 and r['verlies_pct']==(20 if watts==240 else 16.67)
 if watts==240:
  f=r['na_vol']
  assert abs(f['dc_wh']-8.03)<.01 and len(f['curve'])>6
  tpl=next(c['content'] for g in cards for c in g['cards'] if 'Laadcurve' in c.get('title',''))
  out=env.from_string(tpl).render(state_attr=lambda e,k:f if k=='laatste_vol' else None)
  assert '8,03 Wh' in out and '240 W' in out
 else:assert r['na_vol'] is None
print('Flat counter, losses, taper render OK')
r=open('custom_components/vitapower_reader/coordinator.py').read()
exec(r[r.index('def validate_command'):])
now=datetime.now(timezone.utc)
dt_util.utcnow=lambda:now
for soc,hi,power,bms,allowed in [(100,100,-500,500,True),(100,100,-500,0,False),(99,95,-500,500,False),(95,95,-500,500,False),(10,100,500,500,False),(11,100,500,500,True),(101,100,-500,500,False)]:
 states={ 'sensor.'+key:N(state=v,last_reported=now) for key,v in [('batterijlading',soc),('maximaal_laadvermogen_bms',bms),('maximaal_ontlaadvermogen_bms',bms)]}
 limits=(10,hi,2000,2000,100)
 try:validate_command(N(states=states),limits,power)
 except ValueError:assert not allowed
 else:assert allowed and dispatch_frame(power,60,limits)[6]==(250 if power<0 else 25)
print('Reader guards OK')
