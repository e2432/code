import argparse,json,os,urllib.request
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument("--action",required=True);a=p.parse_args()
body=json.dumps({"instance_id":os.environ.get("AFE_INSTANCE_ID"),"action":json.loads(Path(a.action).read_text())}).encode()
r=urllib.request.Request(os.environ.get("READER_URL","http://reader:8000")+"/action",data=body,headers={"Content-Type":"application/json"})
with urllib.request.urlopen(r,timeout=20) as x: print(x.read().decode())
