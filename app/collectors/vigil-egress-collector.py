#!/usr/bin/env python3
import concurrent.futures
import datetime
import json
import os
import subprocess
import tempfile
from pathlib import Path

DEST = Path('/var/lib/vigil-lite/egress.json')
CONFIG_PATH = Path(os.environ.get('VIGIL_EGRESS_CONFIG', '/etc/vigil-lite/egress-regions.json'))
CONFIG = json.loads(CONFIG_PATH.read_text())
COUNTRIES = [(c['country'], int(c['socks_port']), c.get('expected_ip')) for c in CONFIG['countries']]
CLIENT_SUBNET = CONFIG['client_subnet']
ROUTE_TEST_SOURCE = CONFIG['route_test_source']
ROUTE_IFACES = CONFIG.get('route_interfaces', ['sstp0', 'wg-axs-data'])

def run(argv, seconds=4):
    try:
        p = subprocess.run(argv, capture_output=True, text=True, timeout=seconds)
        return p.returncode, p.stdout.strip(), p.stderr.strip()
    except subprocess.TimeoutExpired:
        return 124, '', 'timeout'
    except Exception as exc:
        return 125, '', type(exc).__name__

def probe(country):
    name, port, expected = country
    rc, stdout, stderr = run([
        'curl', '--noproxy', '', '-4', '-fsS',
        '--socks5-hostname', f'127.0.0.1:{port}',
        '--connect-timeout', '4', '--max-time', '10',
        'https://api.ipify.org'
    ], 12)
    observed = stdout if stdout.count('.') == 3 and len(stdout) < 48 else None
    reachable = rc == 0 and bool(observed)
    return {
        'country': name,
        'expected_ip': expected,
        'observed_ip': observed,
        'healthy': reachable,
        'proxy_reachable': reachable,
        'public_ip_observed': bool(observed),
        'expected_ip_match': (observed == expected) if expected is not None else None,
        'error': ('timeout' if rc in (28, 124) else
                  'unexpected exit IP' if rc == 0 and expected is not None and observed != expected else
                  'probe failed' if rc else None),
        'checked_at': datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')
    }

rules = run(['ip', '-4', 'rule', 'show'])[1]
route_reports = {
    iface: run(['ip', '-4', 'route', 'get', '1.1.1.1', 'from', ROUTE_TEST_SOURCE, 'iif', iface])[1]
    for iface in ROUTE_IFACES
}
fw = run(['iptables', '-S', 'FORWARD'])[1]
engine = run(['systemctl', 'is-active', 'sing-box-axs-test.service'])[1]
smart = run(['systemctl', 'is-active', 'axs-smart-routing.service'])[1]
guard = run(['systemctl', 'is-active', 'axs-smart-guard.service'])[1]
policy = any(CLIENT_SUBNET in line and 'lookup 177' in line for line in rules.splitlines())
guarded = any(CLIENT_SUBNET in line and '-j AXS_SMART_GUARD' in line for line in fw.splitlines())
active = (policy and any('dev sb-axs' in route for route in route_reports.values())
          and smart == 'active' and engine == 'active' and guarded and guard == 'active')
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
    results = list(pool.map(probe, COUNTRIES))
report = {
    'checked_at': datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'),
    'routing_active': active,
    'policy_installed': policy,
    'firewall_guard_installed': guarded,
    'engine_active': engine == 'active',
    'route_via_tun': any('dev sb-axs' in route for route in route_reports.values()),
    'countries': results,
    'health_note': 'Successful exit probe and exact expected-IP match are different signals. Probes do not prove full end-to-end leak protection.'
}
DEST.parent.mkdir(parents=True, exist_ok=True)
fd, tmp = tempfile.mkstemp(prefix='egress-', suffix='.json', dir=DEST.parent)
try:
    with os.fdopen(fd, 'w') as f:
        json.dump(report, f)
        f.flush()
        os.fsync(f.fileno())
    os.chmod(tmp, 0o644)
    os.replace(tmp, DEST)
finally:
    if os.path.exists(tmp):
        os.unlink(tmp)
print('routing_active=', active, 'healthy=', sum(x['healthy'] for x in results), '/4')
