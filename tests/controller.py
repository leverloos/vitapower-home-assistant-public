"""Simulate control decisions using only source files and deterministic inputs."""
import ast
from pathlib import Path
from types import SimpleNamespace
import yaml

root = Path("custom_components/vitapower_energy_manager")
def module(name, **bindings):
    tree = ast.parse((root / (name + ".py")).read_text(encoding="utf-8"))
    tree.body = [node for node in tree.body if not (isinstance(node, ast.ImportFrom)
                 and (node.level or node.module.startswith("homeassistant")))]
    exec(compile(tree, name, "exec"), bindings)
    return SimpleNamespace(**bindings)

pv = module("solar_balance")
ctrl = module("controller", pv=pv, callback=lambda fn: fn)
profile = module("load_forecast", dt_util=SimpleNamespace(as_local=lambda x:x))
settings = yaml.safe_load((root/"dispatch.yaml").read_text(encoding="utf-8"))["input_select"]
c = {k:int(settings["vitapower_"+k]["options"][0]) for k in ctrl.SETTINGS}
t = 1800000000
d = dict(window=(0,0),soc=50,cap=4,cost=.30,net=445,house=400,enabled=True,
         full=False,auto=True,ready=True,planned=False,charged=0,
         charge_limit=2100,discharge_limit=2000)
p = dict(mode="laden", until=t+3600, extra=None, wait_regular=False)
def power(**changes):
    return ctrl.target(t,c,d|changes,p)[0]
assert power(soc=100)==-2000 and power(soc=100,charge_limit=415)==-415
assert power(soc=100,charge_limit=0)==0 and power(soc=101)==0
assert ctrl.target(t,c|dict(soc_max=90),d|dict(soc=90),p)[0]==0
assert ctrl.target(t,c,d,p|dict(solar_goal=50))[0]==0
assert ctrl.target(t,c,d,p|dict(extra=t,goal=45))[0]==0
assert power(net=None)==power(meter_age=4)==power(auto=False)==0
p["mode"]="ontladen"
assert power()==360 and power(soc=10)==0 and power(net=-1)==0
assert power(planned=True,full=True)==2000 and power(charged=t-10)==0
raw=[dict(start=t+3600*i,end=t+3600*(i+1),value=v) for i,v in enumerate([.33,.23,.4,.18])]
assert ctrl.plan(t,c,d,{},raw)["hours"]==[t+3600,t+10800]
assert not ctrl.slots_for(raw[1:],t,t+14400,0,0)[0]
assert not ctrl.slots_for(raw+raw[:1],t,t+14400,0,0)[0]
f=d|dict(forecast={t:500})
s={"KNMI":{t:450},"Open-Meteo":{t:400}}
assert pv.balance(t,c,f,s,1000,"Actief")[1][t]==320
assert not pv.balance(t,c,f,s,0,"Actief")[0]["actief"]
assert not pv.balance(t,c,f,s,1000,"Simulatie")[0]["actief"]
hist={t-3600*i:(200,"B") for i in range(1,169)}
assert profile.predict(hist|{t:(9999,"B")},t,1,50)[0]["w"]==200
print("OK: control limits, schedule, solar and household")
