from pathlib import Path
from unittest.mock import Mock
from types import SimpleNamespace as N
import ast,asyncio
tree=ast.parse(Path('custom_components/vitapower_energy_manager/shelly_meter.py').read_text())
tree.body=[i for i in tree.body if not (isinstance(i,ast.ImportFrom) and i.module.startswith('homeassistant'))]
callback=lambda f:f
tree.body=[i for i in tree.body if not isinstance(i,ast.Try)]
URL='http://example.invalid'
exec(compile(tree,'meter','exec'))
dt_util=Mock()
now=1800000000.4
time=lambda:now
out=[]
c=ShellyMeter(N(hass=N(is_running=True,states=N(async_set=lambda k,v,d:out.append(d)))))
rows=[[0,-460,230,2,460,1,50,300,100],[1,690,230,3,690,1,50,400,0],[2,0,230,0,0,0,50,0,0]]
def msg(seq,age=0,ch=rows):
 c.receive(N(data={'new_state':N(state=str(seq),attributes=dict(v=1,seq=seq,ts=int(now)-age,up=117, ch=ch))}))
async def run():
 global now
 msg(21)
 assert out[-1]['em1:0']['act_power']==-460 and out[-1]['em1data:0']['total_act_ret_energy']==100
 msg(21)
 msg(22,5)
 msg(22,0,rows[:2])
 msg(22,-6)
 assert c.count==1 and c.invalid==3
 now+=1
 msg(23)
 assert c.missing==1
 for n in range(24,84):
  now+=1
  msg(n)
  await c.tick(None)
 assert c.count==62 and c.polls==0
 async def fail():raise TimeoutError()
 c.fetch=fail
 now+=3.1
 await c.tick(None)
 assert out[-1]['meetmoment']==0 and c.errors==1
 async def ok():return decode(unpack(rows))
 c.fetch=ok
 now+=1
 await c.tick(None)
 assert out[-1]['bron']=='HTTP'
 now+=1
 msg(88)
 assert out[-1]['bron']=='MQTT'
 async def race():
  msg(91)
  return unpack(rows)
 now+=3
 c.fetch=race
 await asyncio.gather(c.tick(None),c.tick(None))
 assert out[-1]['bron']=='MQTT' and c.polls==3
 print('OK 60s no HTTP, failover, recovery, race, stale, counters, duplicates, gaps')
asyncio.run(run())
