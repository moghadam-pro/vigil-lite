# Architecture and component boundaries

## Scope

Vigil is a read-only observability system for a multi-region VPN and routing environment. It must not be a control-plane API for changing live VPN credentials, routing policies, or firewall rules. A dashboard failure must never disable the underlying routing or firewall guard.

## Confirmed execution model

The operator's deployment showed four Python-based systemd services:

| Role | Observed executable path | Lifecycle |
| --- | --- | --- |
| Lite HTTP backend | `/opt/vigil-lite/server.py` | Long-running |
| Device inventory | `/usr/local/sbin/vigil-device-collector.py` | Timer-driven, one-shot |
| Egress health | `/usr/local/sbin/vigil-egress-collector.py` | Timer-driven, one-shot |
| Persisted history | `/usr/local/sbin/vigil-history-collector.py` | Timer-driven, one-shot |

The server runs behind an HTTPS reverse proxy and Basic Authentication. The backend binds to loopback. Do not publish the operator's private URL prefix or internal port in this repository.

The egress monitor probes four regional local SOCKS endpoints and compares observed outbound IPs with configured expectations. Its legacy boolean `healthy` conflates **probe connectivity** and **expected-IP match**, which must be split.

Device collection obtains DHCP leases and live Wi-Fi registrations from a router over SSH. DHCP lease presence is **not** evidence of a connected device. The legacy collector stopped when its SSH target was no longer reachable on the previous VPN transport.

A history collector stores device presence and traffic summaries. Historic lease `last_seen` must not be substituted for an observed Wi-Fi association.

## Transport-independent identity

The router may be reachable through a primary data tunnel, an alternate data tunnel, or a separately scoped management tunnel. Do not hard-code a single VPN interface address as router identity.

Recommended configuration model:

```text
router_id: edge-router
transport_candidates:
  - management_wireguard
  - sstp_fallback
  - data_wireguard
collect_via: first authenticated and authorized candidate
```

Prefer a dedicated, minimally privileged management identity. Probe access without compromising a data-plane kill switch. VPN peer addresses and SSH allow rules belong in private deployment configuration.

## Networking and fail-closed design

The operator validated an SSTP backup path with a preserved WireGuard configuration. A dedicated policy-routing table sends authorized client-subnet traffic through a local smart-routing TUN device. Its unreachable default is a fail-closed fallback. The forwarding guard accepts only the intended smart-routing egress and drops all other destinations.

The guard reconciler is invoked by systemd and a recurring timer. Interface identifiers can change after reconnection; resolve them using configured, authenticated peer details rather than assuming a fixed `pppN` index.

**Important limitations:** The observed deployment had not yet been tested through an actual host reboot. Alternate transport return-route ownership and transition to WireGuard must be explicitly tested; never assume that a working SSTP return route is correct for another transport.

## Lite versus Pro

The user reported that Pro stopped working after the Lite/Pro separation. Available evidence confirms only the Lite service and its reverse proxy. **No Pro service definition or source tree was supplied.**

The separation must be independently auditable:

- Separate service identities and bind addresses.
- Explicit reverse-proxy locations and authentication scopes.
- Separate UI entrypoints and asset routes.
- Shared versioned data contracts, not mutually dependent HTML routes.
- Health endpoints and regression checks for each edition.

Do not infer Pro's implementation or current error from the observed Lite configuration.

## Operational invariants

1. Monitoring is read-only and optional to forwarding.
2. Stale data never implies Online or Healthy.
3. An egress IP mismatch does not necessarily mean tunnel unavailable.
4. WireGuard handshake and SSTP session age are different metrics.
5. No collector may publish production credentials, private paths, or client identifiers into public artifacts.
6. Application availability, data freshness, and route reachability are separately reported.
