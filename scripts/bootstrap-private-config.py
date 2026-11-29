#!/usr/bin/env python3
"""One-time local migration of embedded legacy settings; never print or upload secrets."""
import ast
import ipaddress
import json
import os
import re
from pathlib import Path

if os.geteuid() != 0:
    raise SystemExit('Run with sudo on the original production server')
config_dir = Path('/etc/vigil-lite')
# The directory may already contain the Nginx Basic Auth file.
# Preserve existing directory ownership and access modes: tightening an
# existing directory to 0700 breaks Nginx's ability to read htpasswd.
if not config_dir.exists():
    config_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(config_dir, 0o700)
elif not config_dir.is_dir():
    raise SystemExit('Configuration location exists but is not a directory')

def save(name, value):
    p = config_dir / name
    if p.exists():
        print(f'{name}: already exists; preserved')
        return
    fd = os.open(p, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, 'w') as handle:
        json.dump(value, handle, indent=2)
        handle.write('\n')
    print(f'{name}: created (mode 0600; content not displayed)')

def ask(question, default=''):
    value = input(question + (f' [{default}]' if default else '') + ': ').strip()
    return value or default

legacy_device = Path('/usr/local/sbin/vigil-device-collector.py').read_text()
legacy_egress = Path('/usr/local/sbin/vigil-egress-collector.py').read_text()

ssh_target_match = re.search(r"'([\w.-]+@[0-9.]+)',\s*path", legacy_device)
key_match = re.search(r"^KEY\s*=\s*['\"]([^'\"]+)['\"]", legacy_device, re.M)
net_match = re.search(r"ip_network\(['\"]([^'\"]+)['\"]\)", legacy_device)
legacy_target = ssh_target_match.group(1) if ssh_target_match else 'vigil-monitor@'
legacy_user, _, legacy_host = legacy_target.partition('@')
ssh_host = ask('Router SSH host (private endpoint; never committed)', legacy_host)
ssh_user = ask('Read-only router SSH username', legacy_user)
ssh_key = ask('Private SSH key path', key_match.group(1) if key_match else '')
client_subnet = ask('Wi-Fi client CIDR', net_match.group(1) if net_match else '')
active_if = ask('Active tunnel interface for traffic sampling', 'sstp0')
if not ssh_host or not ssh_user or not ssh_key or not client_subnet:
    raise SystemExit('Missing required router settings; no further changes applied')
ipaddress.ip_network(client_subnet)
save('device-collector.json', dict(router_host=ssh_host, ssh_user=ssh_user, ssh_key=ssh_key,
                                   client_subnet=client_subnet, counter_interface=active_if))

regions = None
for node in ast.parse(legacy_egress).body:
    if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'COUNTRIES' for t in node.targets):
        regions = ast.literal_eval(node.value)
        break
if not regions:
    print('Could not migrate regional egress definitions automatically; enter them manually')
    regions = []
    for name in ['ireland','turkey','oman','iran']:
        regions.append((name, int(ask(f'{name} local SOCKS port')), ask(f'{name} expected exit IPv4')))
route_source_match = re.search(r"'from',\s*'([^']+)',\s*'iif'", legacy_egress)
source = ask('Policy route test client source (private IP)', route_source_match.group(1) if route_source_match else '')
if not source:
    raise SystemExit('Route test source must be set')
ipaddress.ip_address(source)
save('egress-regions.json', dict(client_subnet=client_subnet, route_test_source=source,
   route_interfaces=['sstp0','wg-axs-data'],
   countries=[dict(country=name,socks_port=port,expected_ip=expected) for name,port,expected in regions]))
print('Private bootstrap completed. Never commit /etc/vigil-lite.')
