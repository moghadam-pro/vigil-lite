"""HTTP regression check for the Lite/Pro split using a local isolated backend."""
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

app = Path(__file__).resolve().parents[1] / 'app' / 'lite'
proc = subprocess.Popen(
    [sys.executable, str(app/'server.py')],
    env={**os.environ,'VIGIL_APP_DIR':str(app)},
    stdout=subprocess.DEVNULL,stderr=subprocess.PIPE
)
try:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for attempt in range(25):
        try:
            opener.open('http://127.0.0.1:8766/', timeout=1).close()
            break
        except OSError:
            time.sleep(.1)
    for path, is_pro in [('/',False),('/pro',True),('/pro/',True),('/pro/index.html',True)]:
        response=opener.open('http://127.0.0.1:8766'+path,timeout=3)
        body=response.read()
        assert response.status == 200 and (b'PRO WI-FI DEVICES' in body) == is_pro, path
    print('PASS: Lite root and three Pro entrypoints')
finally:
    proc.terminate()
    proc.wait(timeout=5)
