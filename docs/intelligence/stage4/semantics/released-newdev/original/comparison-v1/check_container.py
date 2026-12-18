"""Record only explicit non-secret isolation fields of the current local evaluator."""
from pathlib import Path
import json
import subprocess
import re
import sys
import os

base=Path(__file__).resolve().parent
plan=json.loads((base/'plan.json').read_text())
key=sys.argv[1]
if key not in plan["order"]: raise ValueError("attempt")
def docker(*args):
    return subprocess.check_output(["docker","--host=unix:///var/run/docker.sock",*args],text=True,
           env={"PATH":os.environ['PATH'],"HOME":"/nonexistent","DOCKER_CONFIG":"/nonexistent"}).strip()

name=docker("ps","--filter","name=adbot-private-dev-","--format","{{.Names}}")
if not re.fullmatch(r'adbot-private-dev-[a-f0-9]{16}',name): raise ValueError("no unique live worker")
fields={
 "image":".Image","user":".Config.User","network":".HostConfig.NetworkMode",
 "readonly":".HostConfig.ReadonlyRootfs","capdrop":".HostConfig.CapDrop","security":".HostConfig.SecurityOpt",
 "namespaces":".HostConfig.IpcMode","process_limit":".HostConfig.PidsLimit",
 "memory_limit":".HostConfig.Memory","cpu_limit":".HostConfig.NanoCpus","started":".State.StartedAt",
 "binds":".Mounts",
}
fmt='{' + ','.join('"'+k+'":{{json '+v+'}}' for k,v in fields.items()) + '}'
data=json.loads(docker("inspect","--format",fmt,name))
data['binds']=[{"destination":r["Destination"],"readonly":not r["RW"],"type":r["Type"]} for r in data['binds']]
if not (data["image"]==plan["image"] and data["user"]=="1000:1000" and data["network"]=="none" and
        data["readonly"] and data["capdrop"]==["ALL"] and "no-new-privileges" in data["security"]):
    raise ValueError('bad isolation')
mounts=[r for r in data['binds'] if r['type']=='bind']
if (not all(r['readonly'] for r in mounts) or {r["destination"] for r in mounts}!=
   {'/adapter.py','/engine/app','/opt/runtime/share/adbot/'+plan['asset_id']}):
    raise ValueError("bad binds")
data.update({"name":name, "attempt":key})
with (base/(key+'.isolation.json')).open('x') as f:
    json.dump(data,f,indent=2,sort_keys=True)
    f.write('\n')
print(json.dumps(data,sort_keys=True))
