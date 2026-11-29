# Known issues and observed evidence

This file captures incident evidence as observed on **2026-11-29**. Addresses and sensitive configuration have been removed.

## 1. Device inventory fails after transport migration — confirmed

**Symptom:** device collector service exits nonzero; dashboard continues showing misleading client data.

**Evidence:** the collector attempts router SSH through its original WireGuard data address. After SSTP became the active transport, the old address was unavailable. Changing the collector target to the SSTP peer address did not restore it: ICMP passed, but TCP/22 timed out.

**Likely boundary:** reachability and router-side SSH authorization, not Python syntax or the reverse proxy. Do not open SSH globally to fix monitoring.

**Fix strategy:**
- Audit router management service and input firewall, restricted to the authenticated gateway's intended source and tunnel.
- Move endpoint selection into local configuration and support transport failover.
- Put a bounded timeout around collection; when unreachable, publish status `unknown` with `collection_error` and preserve previous observations as historical only.
- Store `sampled_at`, `last_success_at`, and `data_age_seconds` separately.
- Test lease-only, Wi-Fi-registered, recently disconnected, and collector-unreachable states.

## 2. Oman shown as Unavailable despite reported successful use — unresolved

**Symptom:** four-country probe reports 3/4 healthy; operator says Oman path works.

**Evidence:** legacy code defines fixed expected egress addresses and reports `healthy = probe_success AND observed_ip == expected_ip`. Aggregate output does not name which country failed. The actual probe result for Oman was not supplied.

**Fix strategy:**
- Separate `proxy_reachable`, `public_ip_observed`, `expected_ip_match`, `probe_error`, and `checked_at`.
- Display `reachable / unexpected IP` rather than `unavailable` on a mismatch.
- Keep expected values in ignored local configuration, never the public repository.
- Investigate country-specific results before changing expectations.

## 3. Pro edition unavailable — unverified cause

**Symptom:** Pro stopped working after the Lite/Pro split.

**Known:** Lite HTTP service runs on loopback and responds successfully; its reverse-proxy route is protected. No Pro process, proxy configuration, asset structure, or error logs were provided.

**Audit:** collect sanitized Pro-related systemd units, listening ports, reverse-proxy server/location mappings, source paths, HTTP statuses at intended entrypoints, and service logs. Confirm Lite and Pro independently. Do not change working Lite routes prematurely.

## 4. Incomplete time semantics and historical claims — confirmed design gap

**Symptom:** operator cannot determine when displayed data or handshake was last observed; online clients may be stale.

**Action:** implement documented time fields and source-specific semantics in [data-contract.md](data-contract.md), with explicit `stale` thresholds and UI presentation.

## 5. SSTP throughput below WireGuard speed test — observed

Ordinary browsing appeared acceptable, while speed tests were markedly slower than WireGuard. SSTP encapsulates traffic over TCP and can suffer TCP-over-TCP head-of-line blocking. Host CPU did not show saturation during sample capture. The smart-routing TUN MTU was lower than the SSTP PPP MTU; MSS clamping was adjusted conservatively. No controlled throughput benchmark was supplied. Do not attribute all speed loss to one metric.

## 6. Recovery / public export gaps

An SSTP fail-closed reconciler was installed with systemd and a periodic timer, and policy route to the smart-routing TUN was verified. Reboot and transport switchover tests remain outstanding. Its source is not yet copied into this repository.

A complete, independent public source release requires auditing all deployed code and static assets plus a safe configuration boundary; see [source-import.md](source-import.md).

## Verification checklist

- [ ] Router SSH telemetry reachable over authorized management transport
- [ ] Device collector error produces Unknown/Stale, not cached Online
- [ ] Oman probe reports independent connectivity and IP-match status
- [ ] Pro entrypoint, API, and static assets pass smoke tests
- [ ] All widgets display sampled-at and age
- [ ] WG peers show latest real handshake; SSTP shows session timestamps
- [ ] SSTP/WG transport switch tested without DNS or forwarding leaks
- [ ] Server reboot and guard restoration tested in a maintenance window
- [ ] No private infrastructure details in public Git history
