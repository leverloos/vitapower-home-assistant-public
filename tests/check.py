"""Offline checks. Run from the repository root with Python 3.11+."""
from pathlib import Path
import ast, json, os, re, subprocess, sys
import yaml
from jinja2 import Environment

if not __debug__:
    sys.exit("Run without -O. Tests use assertions.")
os.chdir(Path(__file__).resolve().parents[1])
yaml.SafeLoader.add_constructor("!include", lambda loader, node: loader.construct_scalar(node))
env=Environment()
for name in ("as_timestamp","timestamp_custom","float","int","bool","as_datetime","as_local","is_number","iif","timestamp_local","average","multiply"):
    env.filters.setdefault(name, str)
def templates(value):
    if isinstance(value, dict):
        for v in value.values(): templates(v)
    elif isinstance(value, list):
        for v in value: templates(v)
    elif isinstance(value,str) and ("{{" in value or "{%" in value):
        env.from_string(value)
clients=[]
for folder in ("custom_components","config"):
    for file in Path(folder).rglob("*"):
        if not file.is_file() or file.name=="local_settings.py" or "__pycache__" in file.parts:
            continue
        data=file.read_text(encoding="utf-8")
        if file.suffix==".json": json.loads(data)
        if file.suffix==".py":
            tree=ast.parse(data,filename=str(file))
            clients.extend(file.as_posix() for node in ast.walk(tree) if isinstance(node,ast.Call)
                           and getattr(node.func,"id","")=="AsyncModbusTcpClient")
        if file.suffix==".yaml":
            if data.startswith("!include "):
                assert Path(data.split()[1]).is_file()
            else: templates(yaml.safe_load(data))
assert clients==["custom_components/vitapower_reader/coordinator.py"]
cfg=yaml.safe_load(Path("config/configuration.fragment.yaml").read_text(encoding="utf-8"))
topic=cfg["mqtt"]["sensor"][0]["state_topic"]
assert topic==cfg["mqtt"]["sensor"][0]["json_attributes_topic"]
assert '"'+topic+'"' in Path("shelly/vitapower.js").read_text(encoding="utf-8")
for script in ("reader","controller","measurement","mqtt"):
    subprocess.run([sys.executable,"-X","utf8",f"tests/{script}.py"],check=True)
print("All offline checks passed")
