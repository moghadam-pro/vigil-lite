# Engineering handoff: condensed operations record

**Date of source session:** 2026-11-29. **Document type:** sanitized summary, not a raw conversation transcript.

## Goal

Operate a user-facing, read-only dashboard that accurately reports VPN and multi-country egress state, online users, traffic, and timestamps while the router switches between WireGuard and SSTP transports. Keep existing VPN data-plane routes intact and fail closed.

## Chronology

1. **WireGuard degraded from the origin network.** Existing data and management tunnels were retained for future use; the router continued to have ordinary upstream internet.
2. **Independent SSTP fallback was introduced.** A TLS-authenticated SSTP server and a MikroTik SSTP client established a point-to-point session. Ping confirmed reachability of the tunnel peer.
3. **Smart routing reused existing infrastructure.** Linux policy routing selected the smart-routing table; forwarding rules restricted client-subnet traffic to the smart-routing TUN, with a drop fallback. Router source policy preferred SSTP while retaining WireGuard settings.
4. **Internet was restored to Wi-Fi clients.** Router forward counters increased and user confirmed regular browsing worked.
5. **Speedtest was slower over SSTP than WireGuard.** The team reviewed TCP RTT, retransmissions, TUN MTU, interface counters, and server load. MSS clamp was adjusted conservatively; no rigorous throughput benchmark was completed.
6. **Fail-closed recovery was installed.** A systemd reconciliation service and 15-second timer installed a general source-subnet forwarding guard, policy-routing rules, and active SSTP return route. Verified operational route selected smart-routing TUN; drop fallback had zero hits at that sample.
7. **Monitoring problems were identified.** Lite backend ran, but device collector failed after router management target changed. An alternate tunnel IP was pingable but TCP SSH was not; the collector remained failed. A four-country probe showed three of four exact-IP matches while the Oman egress was reportedly functional. History one-shot service completed regularly.
8. **Pro outage remains unresolved.** The original Lite/Pro split had been performed earlier, but no Pro code or proxy/service configuration was available in the session.

## Confirmed last observations (not real-time)

- The SSTP client was connected and had an authenticated PPP peer.
- The SSTP return route and policy lookup through the smart-routing TUN worked.
- The fail-closed guard had an explicit allow-only-TUN rule and a default drop.
- The monitor API returned a successful local HTTP response, but this did **not** validate the freshness of its data.
- The device collector exited with an SSH connection timeout.
- Regional probe summary was 3/4; the specific failing region was **not confirmed** by the aggregate log.
- The history collector updated device history and WireGuard interface summaries on its timer.

## Outstanding high-risk work

1. Confirm fail-closed persistence after an actual reboot, and handle transport-switch return-route ownership safely.
2. Fix SSH telemetry through a restricted management channel, or gracefully degrade to Unknown.
3. Correct IP-match and availability semantics for regional egress.
4. Restore Pro and verify Lite/Pro isolation.
5. Include real handshake/session timestamps, last success, latest sample, data age, and source on every widget.
6. Audit and migrate original deployed source without disclosing sensitive configuration.

## Do not assume

- A running collector service means data is recent.
- An IP mismatch means a region is unreachable.
- A DHCP lease indicates a client is online.
- An SSTP connection has a WireGuard-compatible handshake timestamp.
- A dashboard bug requires modifying the live VPN firewall.
- This repository includes the live application source until that source has been explicitly copied and audited.
