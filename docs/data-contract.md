# Monitoring data contracts

## Principles

A service being running, a tunnel being connected, traffic flowing, a health check passing, and a measurement being fresh are separate claims. Encode them separately. Time values are UTC ISO 8601 with a timezone offset; display relative age and viewer-local time in the UI.

## Common envelope

```json
{
  "schema_version": 1,
  "sampled_at": "2026-11-29T12:00:00Z",
  "last_success_at": "2026-11-29T11:59:30Z",
  "collection_status": "ok",
  "collection_error": null,
  "source": "egress-health"
}
```

Never send a static fixture timestamp to a production dashboard. These are illustrative values only.

`collection_status`: `ok`, `partial`, `error`, or `stale`. Age thresholds must be configurable per source.

## Regional egress

```json
{
  "region": "oman",
  "proxy_reachable": true,
  "public_ip_observed": true,
  "expected_ip_match": false,
  "status": "reachable_mismatch",
  "checked_at": "2026-11-29T12:00:00Z",
  "last_success_at": "2026-11-29T11:58:00Z",
  "error": null
}
```

For a publicly shared dashboard, public IP values should not be exposed; use booleans or redacted identifiers. `unavailable` is appropriate only when the reachability test fails, **not** merely when expected-IP comparison differs.

## Devices

```json
{
  "device_id": "opaque-local-id",
  "status": "online",
  "evidence": "wifi_registration",
  "sampled_at": "2026-11-29T12:00:00Z",
  "last_associated_at": "2026-11-29T12:00:00Z",
  "last_seen_at": "2026-11-29T12:00:00Z"
}
```

`online` requires fresh registration/session evidence. A bound DHCP lease alone is not Online. If the collector fails, report Unknown and retain prior association only as a historical timestamp. MAC addresses, hostnames, and client IPs are private data and must not go into public fixtures.

## VPNs

WireGuard peers:

```json
{
  "protocol": "wireguard",
  "status": "recent_handshake",
  "last_handshake_at": "2026-11-29T11:59:50Z",
  "last_handshake_age_seconds": 10,
  "sampled_at": "2026-11-29T12:00:00Z"
}
```

SSTP sessions:

```json
{
  "protocol": "sstp",
  "status": "connected",
  "connected_at": "2026-11-29T11:50:00Z",
  "last_activity_at": "2026-11-29T11:59:58Z",
  "sampled_at": "2026-11-29T12:00:00Z"
}
```

SSTP does not expose a WireGuard-style last-handshake timestamp. Label its session-start and last-activity signals accurately.

## Traffic

Use monotonically increasing interface counters for totals and compute rates from two valid samples. Record counter resets, reconnects, or interface replacements. Store `sampled_at` for every data point. Present byte/bit units explicitly.

## UI semantics

Every card, row, detail modal, and chart has:

- **Updated:** viewer-local absolute time plus timezone.
- **Age:** relative time since last successful sample.
- **Source:** e.g. server interface, router SSH, authenticated tunnel session, health probe.
- **Quality:** live, delayed, stale, unavailable, or unknown.
- **Error:** actionable message if a collector failed.

Use clearly differentiated states: **Online**, **Offline**, **Unknown**, **Stale**, **Reachable (IP mismatch)**. Do not infer Offline from missing telemetry.
