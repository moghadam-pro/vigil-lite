# Deployment and recovery runbook

## Deployment inventory

The confirmed installation uses a Linux VM, Python-based Lite backend, three one-shot collectors, systemd timers, an HTTPS reverse proxy, Basic Authentication, and a local persistent data directory.

The exact deployed source, Pro unit, environment files, authentication material, and reverse-proxy paths are intentionally **not included** in this public baseline.

## Safe deployment sequence

1. Obtain and inspect the deployed sources (see [source-import.md](source-import.md)).
2. Build clean local configuration from `.env.example` or private service configuration. Do not hard-code real server/router addresses or regional public IPs.
3. Install collectors and backend as non-root users where possible. If a probe must inspect privileged state, grant a dedicated minimal capability or narrowly scoped helper, not broad unrestricted root.
4. Create an application-owned data directory outside the Git checkout.
5. Install systemd unit/timer templates with correct executable and `WorkingDirectory` locations.
6. Configure HTTPS reverse proxy and authentication independently for Lite and Pro.
7. Validate reverse-proxy routes, asset paths, CSP, cache policy, and health endpoints.
8. Verify collector timestamps, freshness errors, and Pro/Lite separation.
9. Only then enable timers; never modify a working VPN data plane as a dashboard deployment side effect.

## Observed service topology

- `vigil-lite.service`: continuously running backend.
- `vigil-devices.service`: one-shot router Wi-Fi/DHCP collector.
- `vigil-egress-monitor.service`: one-shot regional probe collector.
- `vigil-history.service`: one-shot historical aggregation.
- Corresponding timers trigger one-shot services. `inactive (dead)` **after success** is normal for those services.

The backend should use loopback-only listen sockets behind an authenticated proxy. Keep Pro on a separate, verified entrypoint.

## Read-only diagnostics

```bash
systemctl list-timers --all | grep -E 'vigil'
systemctl status vigil-lite vigil-devices vigil-egress-monitor vigil-history --no-pager
journalctl -u vigil-devices.service -n 40 --no-pager
journalctl -u vigil-egress-monitor.service -n 40 --no-pager
```

Redact logs before sharing. A collector can fail while the UI still returns HTTP 200.

## Before restart or deployment

- Confirm live tunnel state and current active routes.
- Capture configuration and database backups **outside** this repository.
- Confirm the backend and Pro service unit names.
- Run syntax/compile and fixture-based tests on the new code.
- Confirm authenticated health endpoint access from loopback.
- Plan fast rollback by restoring the previous service version without touching VPN policies.

## Rollback

Return only the affected dashboard application or collector to its last verified artifact. Do not indiscriminately restart routing, WireGuard, SSTP, or the reverse proxy. If health data collection fails, disable the affected collector timer and surface data as Stale/Unknown instead of showing the last online state indefinitely.

## Backup / restore boundaries

Back up source, local configuration, and database separately; encrypt the private configuration and backups. Never copy production database contents or unredacted `systemctl cat` outputs into Git.
