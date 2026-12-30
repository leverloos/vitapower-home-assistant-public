from __future__ import annotations
import logging
from dataclasses import dataclass
import ast,json,yaml,jinja2,asyncio
from datetime import datetime,timedelta,timezone
from math import isfinite
from types import SimpleNamespace as N
from pathlib import Path
root=Path('custom_components')
data={'r':(root/'vitapower_reader/coordinator.py').read_text()}
dt_util=N(utcnow=lambda:datetime.now(timezone.utc))
callback=lambda f:f
class RestoreEntity:pass
class SensorEntity:pass
class DataUpdateCoordinator:pass
class UpdateFailed(Exception):pass
PERCENTAGE='%'
tree=ast.parse(data['r'])
tree.body=[a for a in tree.body if not isinstance(a,(ast.Import,ast.ImportFrom))]
exec(compile(tree,'reader','exec'))
y=yaml.safe_load((root/'vitapower_energy_manager/dispatch.yaml').read_text())
now=dt_util.utcnow()
t=now.timestamp()
st={f'input_select.{k}':v['options'][0] for k,v in y['input_select'].items()}
st.update({'sensor.batterijlading':'16','sensor.maximaal_ontlaadvermogen_bms':'2025','sensor.maximaal_laadvermogen_bms':'2025','input_boolean.vitapower_ontlaadplanning':'on','input_boolean.meterkast_vitapower_laadplanning_actief':'off','sensor.batterijcapaciteit':'4','sensor.gemiddelde_batterijkostprijs':'0.3','sensor.energieprijs':'0.31','input_boolean.vitapower_ontladen_vrijgegeven':'on'})
att={'input_datetime.vitapower_ontlaadstart':{'timestamp':t-120},'input_datetime.vitapower_ontlaadeinde':{'timestamp':t+1200},'sensor.vitapower_shelly':{f'em1:{i}':{'act_power':v} for i,v in enumerate([20,900,0])},'sensor.energieprijs':{'raw_today':[N(start=t+3600*i,end=t+3600*(i+1),value=0.3-i*0.001) for i in range(36)]}}
def obj(k):return N(state=st.get(k,'unknown'),attributes=att.get(k,{}),last_reported=now,entity_id=k)
class Fake:
 connected=True
 peak=0
 count=0
 calls=0
 async def read_holding_registers(self,**kwargs):
  self.count+=1
  self.peak=max(self.peak,self.count)
  await asyncio.sleep(.001)
  self.count-=1
  self.calls+=1
  return N(isError=lambda:False,registers=[0]*kwargs.get('count',1))
 write_registers=read_holding_registers
 def close(self):self.connected=False
async def run():
 c=object.__new__(VitaPowerCoordinator)
 c.client=Fake()
 c._closed=False
 c.slave_id=85
 c._bus_lock=asyncio.Lock()
 c.hass=N(states=N(get=obj))
 await asyncio.gather(*[a for i in range(10) for a in (c._async_update_data(),c.async_set_power(500,60))])
 print('max simultaneous:',c.client.peak,'calls:',c.client.calls)
 assert c.client.peak==1 and c.client.calls==70
 for name,value in [('sensor.batterijlading','10'),('sensor.maximaal_ontlaadvermogen_bms','300'),('input_select.vitapower_soc_min','unknown')]:
  old=st[name];st[name]=value
  try:await c.async_set_power(500,60)
  except ValueError:pass
  else:raise AssertionError
  await c.async_set_power(0,60)
  st[name]=old
 assert c.client.calls==73
 await c.async_shutdown()
 assert not c.client.connected
asyncio.run(run())
