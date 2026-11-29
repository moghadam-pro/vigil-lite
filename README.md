# Vigil Lite

**Self-hosted, read-only observability for VPN infrastructure, routing health, traffic, and connected devices.**

Vigil Lite is an operations dashboard project with **Lite** and **Pro** views. This public repository is a **sanitized documentation and recovery baseline** built from the November 2026 operations record. The Python backend, three collectors, configuration bootstrap, and regression test have been imported as reviewed source. The two original HTML views **have not yet been imported**. Deployment remains blocked by the required-file gate until those audited UI files are present. Do not treat this repository as a byte-for-byte backup or a ready-to-deploy production release.

## What it monitors

- VPN tunnels: WireGuard and SSTP, with clear transport-specific status.
- Smart-routing egress health by region: Ireland, Türkiye, Oman, and Iran (configurable; no production addresses in the repository).
- Clients: Wi-Fi association versus DHCP lease versus VPN peer session; these are **different** signals.
- Traffic: interface counters, rates, retention, and sample freshness.
- History: successful collection timestamps, VPN handshake timestamps where supported, and health-check timestamps.
- Lite and Pro views: independent deployment and route contracts, with Pro currently **unverified / reported broken**.

## Current migration state

| Component | State based on 2026-11-29 operator evidence |
| --- | --- |
| Lite application | Running behind an authenticated reverse proxy |
| Lite local HTTP service | Responding successfully on loopback |
| Device inventory collector | **Failed**: its router SSH target was unreachable |
| Four-country egress collector | Running periodically; **3 of 4** exact-IP probes passed in the last observed run |
| History collector | Completing on schedule |
| Router data transport | SSTP active; WireGuard preserved for future use |
| Fail-closed routing | Installed and periodically reconciled; reboot recovery has not been validated |
| Pro application | Reported unavailable; deployment topology and files require audit |

**Observed availability is not a warranty.** The status above is historical, not a live health signal.

## Repository layout

- [Architecture and data flow](docs/architecture.md)
- [Deployment and recovery runbook](docs/deployment.md)
- [GitHub-to-server update procedure](docs/github-deployment.md)
- [Issue investigation and prioritized fixes](docs/known-issues.md)
- [Monitoring data contracts and freshness semantics](docs/data-contract.md)
- [Sanitized engineering handoff](docs/engineering-handoff.md)
- [Public-repository security rules](SECURITY.md)
- [Safe import checklist](docs/source-import.md)

## Architecture (conceptual)

```text
Remote router / VPN peers
         |
  Encrypted transports (SSTP, WireGuard)
         |
     VPN gateway
         |
    Policy routing --> Smart routing engine --> Country egress proxies
         |
     Read-only collectors
     |      |       |
   Devices Egress  History
         \   |    /
       Local data store
             |
      Dashboard backend
             |
       Reverse proxy
         /       \
      Lite       Pro
```

All endpoints, proxy destinations, secrets, certificates, and network addresses are provided **only through local, excluded configuration**.

## Development priorities

1. Import an audited, redacted copy of actual production code and static assets.
2. Repair device collection through the active management transport; return **Unknown** on telemetry loss rather than reusing an old **Online** flag.
3. Reconcile egress reachability independently from an expected public IP comparison, and record failure reasons.
4. Restore the Pro reverse-proxy/service split without affecting Lite.
5. Include timestamps, freshness, and evidence sources on every health card and table.
6. Add tests for stale data, reconnects, and fail-closed behavior.

## Public-repository safety

Do not commit private/public infrastructure IPs, secret routes, authenticated dashboard paths, credentials, SSH keys, private certificates, device identifiers, client inventories, collected JSON/SQLite databases, or raw logs. Read [SECURITY.md](SECURITY.md) before importing server files.

## Source and limitations

The documentation reconstructs the known implementation and incidents from an operator-supported troubleshooting session dated November 29, 2026. Some internals were observed only via shell outputs rather than full file inspection. The backend and collectors are available as reviewed public-safe source. The original deployed **Lite and Pro HTML views are not yet available in this repository**; a complete independent deployment must not be claimed until those files are imported and tested.

## License

No license has been selected yet. Permission to copy or redistribute third-party dependencies is not implied.
