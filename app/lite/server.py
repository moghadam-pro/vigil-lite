import json
import subprocess
import time
from datetime import datetime, timezone
from urllib.parse import urlsplit
from pathlib import Path
from http.server import BaseHTTPRequestHandler, HTTPServer

APP_DIR = Path(__import__('os').environ.get('VIGIL_APP_DIR', '/opt/vigil-lite'))
BASELINE = Path("/var/lib/vigil/traffic/ireland-baseline.env")
INTERFACES = {
    "axS": "wg-axs-data",
    "Turkey": "wg-node01",
    "Oman": "wg-oman-transit",
    "Iran": "wg-iran-egress",
    "Oman Clients": "wg-clients",
    "SaPZ": "wg-sapz-data",
}

HTML = """<!doctype html>
<html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Vigil Lite</title>
<style>
body{font:15px system-ui;background:#101318;color:#e9edf2;
margin:0;padding:30px;max-width:1080px;margin:auto}
h1{font-size:28px}h2{font-size:18px}
small,.muted{color:#99a4b5}
section{background:#1a2029;border:1px solid #303846;
border-radius:14px;padding:22px;margin:16px 0}
.grid{display:grid;grid-template-columns:repeat(auto-fit,
minmax(180px,1fr));gap:12px}
.card{background:#242c37;border-radius:10px;padding:16px}
.num{font-size:25px;font-weight:700;margin-top:8px}
.bar{background:#354052;height:12px;border-radius:8px;overflow:hidden}
.fill{background:#6aa7ff;height:100%;width:0}
table{width:100%;border-collapse:collapse}
td,th{text-align:left;padding:12px;border-bottom:1px solid #303846}
.ok{color:#63d99b}.bad{color:#ff8c82}
.warn{color:#ffca70}
</style>
<h1>Vigil Lite</h1>
<p class="muted">Ireland Routing Hub · Live infrastructure</p>
<section><h2>Traffic Budget</h2>
<div class="grid">
<div class="card"><small>Used</small><div class="num" id="used">—</div></div>
<div class="card"><small>Remaining</small><div class="num" id="remaining">—</div></div>
<div class="card"><small>Budget</small><div class="num">800 GB</div></div>
<div class="card"><small>Status</small><div class="num" id="status">—</div></div>
</div><p></p><div class="bar"><div class="fill" id="fill"></div></div>
<p class="muted" id="period"></p>
</section>
<section><h2>WireGuard Connections</h2>
<table><thead><tr><th>Zone</th><th>Interface</th>
<th>Handshake</th><th>RX / TX</th></tr></thead>
<tbody id="zones"></tbody></table></section>
<p class="muted" id="updated"></p>
<script>
function gb(x){return (x/1e9).toFixed(3)+" GB"}
async function refresh(){
try{
const d=await (await fetch('api/status',{cache:'no-store'})).json();
const b=d.budget;
document.getElementById('used').textContent=
 b.valid?gb(b.used):"Unavailable";
document.getElementById('remaining').textContent=
 b.valid?gb(Math.max(0,b.limit-b.used)):"—";
document.getElementById('fill').style.width=
 b.valid?Math.min(100,b.used/b.limit*100)+"%":"0";
const s=document.getElementById('status');
s.textContent=b.valid?Math.round(b.used/b.limit*100)+"% · "+b.level:"Counter reset";
s.className=b.level==="critical"?"bad":b.level==="warning"?"warn":"ok";
document.getElementById('period').textContent=
"Since "+b.start+" · RX + TX on ens5";
const tbody=document.getElementById('zones');tbody.replaceChildren();
for(const z of d.zones){
const tr=document.createElement('tr');
for(const value of [z.name,z.interface,
z.age===null?"No handshake":z.age+"s ago",
gb(z.rx)+" / "+gb(z.tx)]){
const td=document.createElement('td');td.textContent=value;tr.appendChild(td);
}
tr.children[2].className=z.age!==null&&z.age<180?"ok":"bad";
tbody.appendChild(tr);
}
document.getElementById('updated').textContent=
"Updated "+new Date().toLocaleString();
}catch(e){document.getElementById('updated').textContent="Collector error: "+e}
}
refresh();setInterval(refresh,30000);
</script></html>"""

def command(*args):
    try:
        return subprocess.check_output(
            args, text=True, timeout=3, stderr=subprocess.DEVNULL
        ).strip()
    except Exception:
        return ""

def bytes_of(interface, direction):
    return int(Path(
        f"/sys/class/net/{interface}/statistics/{direction}_bytes"
    ).read_text())

def read_vigil_egress():
    try:
        from pathlib import Path
        import json
        import datetime
        p = Path('/var/lib/vigil-lite/egress.json')
        d = json.loads(p.read_text())
        t = datetime.datetime.fromisoformat(d['checked_at'].replace('Z','+00:00'))
        d['stale'] = (datetime.datetime.now(datetime.timezone.utc)-t).total_seconds() > 180
        return d
    except Exception:
        return {'routing_active': False, 'stale': True, 'countries': [], 'checked_at': None}

def report():
    config = dict(
        line.split("=",1) for line in BASELINE.read_text().splitlines()
        if "=" in line
    )
    import subprocess
    from datetime import datetime, timezone

    limit = int(config["MONTHLY_LIMIT_BYTES"])
    utc_now = datetime.now(timezone.utc)
    budget_start = utc_now.strftime("%Y-%m-01T00:00:00Z")

    result = subprocess.run(
        ["vnstat", "-i", "ens5", "--json"],
        capture_output=True, text=True, timeout=10,
        check=True
    )

    database = json.loads(result.stdout)
    months = [
        m
        for interface in database.get("interfaces", [])
        if interface.get("name") == "ens5"
        for m in interface.get("traffic", {}).get("month", [])
        if m["date"]["year"] == utc_now.year
        and m["date"]["month"] == utc_now.month
    ]

    valid = len(months) > 0 and limit > 0
    used = (
        int(months[0]["rx"]) + int(months[0]["tx"])
        if valid else 0
    )
    ratio = used / limit if valid else 0

    level = (
        "critical" if ratio >= .95 else
        "warning" if ratio >= .70 else "normal"
    )

    zones=[]
    now=int(time.time())
    for name, iface in INTERFACES.items():
        handshakes = command("wg","show",iface,"latest-handshakes")
        timestamps=[]
        for line in handshakes.splitlines():
            parts=line.split()
            if len(parts)>1 and parts[1].isdigit() and int(parts[1])>0:
                timestamps.append(int(parts[1]))
        transfer=command("wg","show",iface,"transfer")
        total_rx=total_tx=0
        for line in transfer.splitlines():
            parts=line.split()
            if len(parts)>=3:
                total_rx+=int(parts[1])
                total_tx+=int(parts[2])
        zones.append(dict(
            name=name,interface=iface,
            age=max(0,now-max(timestamps)) if timestamps else None,
            last_handshake_at=datetime.fromtimestamp(max(timestamps), timezone.utc).isoformat() if timestamps else None,
            rx=total_rx,tx=total_tx
        ))
    return dict(
        budget=dict(
            valid=valid,used=used,limit=limit,level=level,
            start=budget_start
        ),
        sampled_at=datetime.now(timezone.utc).isoformat(),
        zones=zones,egress=read_vigil_egress()
    )

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        path = urlsplit(self.path).path
        if path.startswith('/pro/api/'):
            path = path[4:]
        if path in ('/', '/index.html'):
            with open(APP_DIR/'lite.html','rb') as view:
                body=view.read()
            self.send_response(200)
            self.send_header('Content-Type','text/html; charset=utf-8')
            self.send_header('Content-Length',str(len(body)))
            self.send_header('Cache-Control','no-store')
            self.end_headers()
            self.wfile.write(body)
            return
        if path in ('/pro', '/pro/', '/pro/index.html'):
            body=(APP_DIR/'index.html').read_bytes()
            self.send_response(200)
            self.send_header('Content-Type','text/html; charset=utf-8')
            self.send_header('Content-Length',str(len(body)))
            self.send_header('Cache-Control','no-store')
            self.end_headers()
            self.wfile.write(body)
            return

        if path == "/":
            data=Path("/opt/vigil-lite/index.html").read_bytes()
            mime="text/html; charset=utf-8"
        elif path == "/api/devices":
            p = Path('/var/lib/vigil-lite/devices.json')
            data = p.read_bytes() if p.exists() else b'{"devices":[],"checked_at":null,"online_count":0,"total_count":0,"collection_status":"unavailable"}'
            try:
                sample = json.loads(data)
                stamp = sample.get('checked_at')
                sample['stale'] = (not stamp) or (time.time()-datetime.fromisoformat(stamp.replace('Z','+00:00')).timestamp()>180)
                if sample['stale']:
                    sample['online_count'] = None
                    for device in sample.get('devices',[]):
                        device['online'] = None
                        device['online_verified'] = False
                    sample['collection_status'] = 'stale'
                else:
                    sample['collection_status'] = 'ok'
                data=json.dumps(sample).encode()
            except Exception:
                data=b'{"devices":[],"online_count":null,"stale":true,"collection_status":"error"}'

            mime = "application/json"
        elif path == "/api/history":
            p = Path("/var/lib/vigil-lite/history.json")
            data = p.read_bytes() if p.exists() else b'{}'
            try:
                sample=json.loads(data)
                stamp=sample.get('checked_at')
                sample['stale'] = (not stamp) or (time.time()-datetime.fromisoformat(stamp.replace('Z','+00:00')).timestamp()>180)
                if sample['stale']:
                    sample['online_count'] = None
                    for device in sample.get('devices',[]):
                        device['online'] = None
                data=json.dumps(sample).encode()
            except Exception:
                data=b'{"devices":[],"online_count":null,"stale":true}'

            mime = "application/json"
        elif path == "/api/status":
            data=json.dumps(report()).encode()
            mime="application/json"
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type",mime)
        self.send_header("Cache-Control","no-store")
        self.end_headers()
        self.wfile.write(data)

HTTPServer(("127.0.0.1",8766),Handler).serve_forever()
