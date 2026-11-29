#!/usr/bin/env python3
"""Read-only RouterOS inventory + passive nft packet counters. No routing verdicts."""
import datetime as dt
import ipaddress
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import tempfile

DB = Path('/var/lib/vigil-lite/devices.db')
STATE = Path('/var/lib/vigil-lite/devices.json')
CONFIG_FILE = Path(os.environ.get('VIGIL_DEVICE_CONFIG', '/etc/vigil-lite/device-collector.json'))
CONFIG = json.loads(CONFIG_FILE.read_text())
KEY = CONFIG['ssh_key']
ROUTER_USER = CONFIG.get('ssh_user', 'vigil-monitor')
ROUTER_HOST = CONFIG['router_host']
NET = ipaddress.ip_network(CONFIG['client_subnet'])
COUNTER_INTERFACE = CONFIG.get('counter_interface', 'sstp0')
TABLE = ['inet', 'vigil_devices']

def command(args, timeout=12, check=True):
    p = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
    if check and p.returncode:
        raise RuntimeError(f'{args[0]} exit={p.returncode}: {p.stderr[:240]}')
    return p.stdout

def router(path):
    return command(['ssh', '-i', KEY, '-o', 'BatchMode=yes', '-o', 'IdentitiesOnly=yes',
                    '-o', 'StrictHostKeyChecking=yes', '-o', 'ConnectTimeout=5',
                    f'{ROUTER_USER}@{ROUTER_HOST}', path], 12)

def entries(s):
    parts = re.split(r'(?m)^\s*\d+\s+(?:[A-Z]+\s+)?(?=[a-z-]+=)', s)
    result = []
    for segment in parts[1:]:
        data = {}
        for m in re.finditer(r'([\w-]+)=(?:"([^"]*)"|([^\s]+))', segment):
            data[m.group(1)] = m.group(2) if m.group(2) is not None else m.group(3)
        result.append(data)
    return result

def is_pro(ip):
    try:
        return ipaddress.ip_address(ip) in NET
    except ValueError:
        return False

def os_hint(host, class_id):
    if 'android-dhcp' in class_id.lower():
        return 'Android (DHCP)'
    if 'msft' in class_id.lower():
        return 'Windows (DHCP hint)'
    if 'iphone' in host.lower() or 'ipad' in host.lower():
        return 'iOS/iPadOS (name hint)'
    if 'macbook' in host.lower():
        return 'macOS (name hint)'
    return 'Unknown'

def nft(args, json_mode=False):
    return command(['nft'] + (['-j'] if json_mode else []) + args)

def ensure_table():
    try:
        nft(['list', 'table', *TABLE])
    except RuntimeError:
        nft(['add', 'table', *TABLE])
    for name, spec in [
        ('upload', '{ type filter hook prerouting priority -290; policy accept; }'),
        ('download', '{ type filter hook postrouting priority 290; policy accept; }')
    ]:
        try:
            nft(['list', 'chain', *TABLE, name])
        except RuntimeError:
            nft(['add', 'chain', *TABLE, name, spec])

def records(chain):
    payload = json.loads(nft(['list', 'chain', *TABLE, chain], json_mode=True))
    found = {}
    for node in payload.get('nftables', []):
        rule = node.get('rule', {})
        comment = rule.get('comment', '')
        marker = f'vigil-{chain}-'
        if not comment.startswith(marker):
            continue
        ip = comment[len(marker):]
        if not is_pro(ip):
            continue
        counter = next((expr.get('counter') for expr in rule.get('expr', []) if 'counter' in expr), None)
        if counter is not None:
            found[ip] = int(counter.get('bytes', 0))
    return found

def nft_add_rule(statement):
    p = subprocess.run(['nft', '-f', '-'], input=statement + '\n',
                       capture_output=True, text=True, timeout=8)
    if p.returncode:
        raise RuntimeError('nft rule install failed: ' + p.stderr[:300])

def ensure_ip(ip, up, down):
    if ip not in up:
        nft_add_rule(f'add rule inet vigil_devices upload iifname "{COUNTER_INTERFACE}" ip saddr {ip} counter comment "vigil-upload-{ip}"')
    if ip not in down:
        nft_add_rule(f'add rule inet vigil_devices download oifname "{COUNTER_INTERFACE}" ip daddr {ip} counter comment "vigil-download-{ip}"')

def main():
    now = dt.datetime.now(dt.timezone.utc)
    stamp = now.isoformat(timespec='seconds')
    today = now.strftime('%Y-%m-%d')
    month = now.strftime('%Y-%m')
    lease_text = router('/ip dhcp-server lease print detail without-paging')
    wifi_text = router('/interface wifi registration-table print detail without-paging')
    leases = entries(lease_text)
    registrations = entries(wifi_text)
    mac_online = {r.get('mac-address', '').upper() for r in registrations}
    ips_online = {(r.get('dhcp-address') or r.get('ip-address', '')) for r in registrations}

    devices = {}
    for lease in leases:
        ip = lease.get('active-address') or lease.get('address', '')
        mac = (lease.get('active-mac-address') or lease.get('mac-address') or '').upper()
        if not is_pro(ip) or not mac or lease.get('status') != 'bound':
            continue
        hostname = lease.get('host-name') or 'Unknown device'
        class_id = lease.get('class-id', '')
        kind = ('Phone' if 'iphone' in hostname.lower() or 'android-dhcp' in class_id.lower() else
                'Computer (inferred)' if 'msft' in class_id.lower() or 'macbook' in hostname.lower()
                else 'Unknown')
        devices[ip] = dict(ip=ip, mac=mac, hostname=hostname, kind=kind,
                           os=os_hint(hostname, class_id),
                           online=(mac in mac_online or ip in ips_online),
                           online_verified=True, dhcp_bound=True)

    ensure_table()
    up, down = records('upload'), records('download')
    for ip in devices:
        ensure_ip(ip, up, down)
    up, down = records('upload'), records('download')
    DB.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB, timeout=10)
    conn.execute('PRAGMA journal_mode=WAL')
    conn.executescript('''
CREATE TABLE IF NOT EXISTS devices(mac TEXT PRIMARY KEY, hostname TEXT, os TEXT, ip TEXT, last_seen TEXT);
CREATE TABLE IF NOT EXISTS snapshots(ip TEXT, direction TEXT, mac TEXT, value INTEGER, PRIMARY KEY(ip,direction));
CREATE TABLE IF NOT EXISTS usage(mac TEXT, day TEXT, upload INTEGER NOT NULL DEFAULT 0, download INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(mac,day));
''')
    for ip, device in devices.items():
        mac = device['mac']
        conn.execute('INSERT INTO devices VALUES(?,?,?,?,?) ON CONFLICT(mac) DO UPDATE SET hostname=excluded.hostname, os=excluded.os, ip=excluded.ip, last_seen=excluded.last_seen',
                     (mac, device['hostname'], device['os'], ip, stamp))
        for direction, value in (('upload', up.get(ip, 0)), ('download', down.get(ip, 0))):
            prev = conn.execute('SELECT mac,value FROM snapshots WHERE ip=? AND direction=?', (ip, direction)).fetchone()
            delta = max(0, value-prev[1]) if prev and prev[0] == mac and value >= prev[1] else 0
            conn.execute('INSERT INTO snapshots VALUES(?,?,?,?) ON CONFLICT(ip,direction) DO UPDATE SET mac=excluded.mac,value=excluded.value',
                         (ip, direction, mac, value))
            if delta:
                conn.execute('INSERT INTO usage(mac,day,upload,download) VALUES(?,?,?,?) ON CONFLICT(mac,day) DO UPDATE SET '
                             + direction + '=usage.' + direction + '+excluded.' + direction,
                             (mac, today, delta if direction == 'upload' else 0,
                              delta if direction == 'download' else 0))
    conn.commit()
    results = []
    for ip, device in devices.items():
        rows = conn.execute('SELECT day,upload,download FROM usage WHERE mac=?', (device['mac'],)).fetchall()
        device['today_upload'] = sum(r[1] for r in rows if r[0] == today)
        device['today_download'] = sum(r[2] for r in rows if r[0] == today)
        device['month_upload'] = sum(r[1] for r in rows if r[0].startswith(month))
        device['month_download'] = sum(r[2] for r in rows if r[0].startswith(month))
        results.append(device)
    conn.close()
    results.sort(key=lambda d: (not d['online'], d['hostname'].lower(), d['ip']))
    report = dict(checked_at=stamp, accounting_since='collector installation (per-IP baseline)',
                  online_count=sum(d['online'] for d in results), total_count=len(results),
                  wifi_registration_count=len(registrations), devices=results,
                  note='Online means present in Wi-Fi registration at check time. DHCP bound alone is not online. Usage is measured from initial collector snapshot, not historical totals. MAC randomization and address changes can affect attribution.')
    fd, tmp = tempfile.mkstemp(prefix='devices-', suffix='.json', dir=str(STATE.parent))
    try:
        with os.fdopen(fd, 'w') as f:
            json.dump(report, f)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, 0o644)
        os.replace(tmp, STATE)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    print('devices=', len(results), 'wifi_registered=', len(registrations), 'online=', report['online_count'])

if __name__ == '__main__':
    main()
