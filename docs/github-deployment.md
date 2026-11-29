# GitHub-to-server deployment

## Current status

The reviewed Lite backend, both Lite and Pro HTML views, and three collectors are now imported under `app/`. The updater will still **refuse to modify production** until the two private JSON configuration files have been created on the server and syntax validation passes. The deployed service remains unchanged until the operator explicitly runs `--apply`.

## Private configuration bootstrap (one time)

Before first deployment, download and review `scripts/bootstrap-private-config.py` on the existing server, then run `sudo python3` on that local copy. It discovers previous hard-coded settings and prompts for router SSH destination, key location, client subnet, and private expected egress endpoints. It writes `/etc/vigil-lite/device-collector.json` and `/etc/vigil-lite/egress-regions.json` with restricted permissions, never to GitHub. Verify the router SSH path separately; a successful bootstrap does not fix a blocked router management port.

## Operator workflow

1. Edit and review the public repository; merge an approved change.
2. On the Ireland server, fetch the exact updater:
   ```bash
   curl -fsSL https://raw.githubusercontent.com/moghadam-pro/vigil-lite/main/scripts/vigil-update.sh -o /tmp/vigil-update.sh
   less /tmp/vigil-update.sh
   sudo bash /tmp/vigil-update.sh --check
   ```
3. When check passes and the change is approved, run in an interactive SSH terminal:
   ```bash
   sudo bash /tmp/vigil-update.sh --apply
   ```
   Confirm by typing `DEPLOY`.
4. Prefer a reviewed tag or commit using `VIGIL_REF` rather than a moving branch for production:
   ```bash
   sudo VIGIL_REF=v1.0.0 bash /tmp/vigil-update.sh --check
   sudo VIGIL_REF=v1.0.0 bash /tmp/vigil-update.sh --apply
   ```

## Explicit file allowlist

- `app/lite/server.py` -> `/opt/vigil-lite/server.py`
- `app/lite/index.html` -> `/opt/vigil-lite/index.html`
- `app/lite/lite.html` -> `/opt/vigil-lite/lite.html`
- `app/collectors/vigil-device-collector.py` -> deployed collector
- `app/collectors/vigil-egress-collector.py` -> deployed collector
- `app/collectors/vigil-history-collector.py` -> deployed collector

No database, authentication configuration, credentials, SSH keys, certificates, environment, private addresses or service configuration is transferred. Only the Lite service is restarted. The three collectors continue on their existing schedules. **Pro is not included until its deployed source and service boundary are inspected.**

## Backup and rollback

On apply, the updater copies all allowlisted production files to a timestamped private directory under `/var/backups/vigil-lite`. It attempts to restore them if an installation command or the Lite process restart fails.

A successful process restart is **not** a full functional test. If pages, API, or collector functionality fail after a successful restart, operator-driven rollback from that private backup is still necessary. Do not restart routing, firewall or VPN services in a dashboard rollback.

## Required safety work

- Import real source from the server after manual secret scanning and rewriting hard-coded addresses into locally supplied configuration.
- Introduce masked interactive prompts for *new* required private values; existing private config remains server-side and must not be overwritten. No prompt is currently necessary.
- Build Lite and Pro smoke tests, basic static validation, and CI secret-scanning.
- Add a dedicated Pro deployment after auditing Nginx routing and any Pro service.
- Move to atomic versioned releases and a documented database migration procedure before enabling unattended updates.

Never publish live monitoring data or secret-bearing backups to this repository. Do not use an unreviewed `curl | bash` shortcut.
