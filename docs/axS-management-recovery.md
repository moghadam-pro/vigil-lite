# Recovering router management through an established SSTP tunnel

## Incident

The gateway can reach the router's SSTP PPP peer (ICMP), while SSH to the earlier WireGuard management address and to the new SSTP peer both time out on TCP/22. This proves the SSTP data path exists, **not** that router management is authorized. The device collector cannot recover until the authenticated SSH path is reachable.

## Secure recovery

From an already-authorized **local** WinBox management session on the router:

1. Enable RouterOS Safe Mode before firewall changes.
2. Inspect service permissions and current firewall sequence:
   ```routeros
   /ip service print detail where name=ssh
   /ip firewall filter print detail where chain=input
   /interface sstp-client monitor [find where name="sstp-axs-ireland"] once
   ```
3. When the SSH service is enabled and its allowed-address list permits the gateway peer, add **one tightly scoped** input accept rule above any general drop:
   ```routeros
   /ip firewall filter add chain=input action=accept in-interface=sstp-axs-ireland src-address=<GATEWAY_SSTP_IP>/32 protocol=tcp dst-port=22 place-before=0 comment="Vigil restricted SSH over SSTP"
   ```
   Use the **actual server-side PPP peer address** from private configuration; never put the operator's production address into this public document.
4. Verify from the gateway:
   ```bash
   ssh -o ConnectTimeout=5 -i <PRIVATE_READ_ONLY_KEY> <MONITOR_USER>@<ROUTER_SSTP_PEER>
   ```
5. Verify the least-privileged monitor identity can read only the required DHCP and Wi-Fi registration tables.
6. Exit Safe Mode to commit the change. Remove the scoped rule if the test fails; keep existing management routes intact.

If `/ip service ssh` is disabled or restricted to other addresses, update that separate restriction **without removing existing authorized networks**. Never open SSH on the public WAN, and never disable the router's data-plane kill switch. If no local or authorized management route exists, no remote server command can directly override the router's input firewall.

## Collector configuration

The collector reads private configuration from `/etc/vigil-lite/device-collector.json`. Set `router_host` to a reachable, authenticated tunnel endpoint, preserve `ssh_key`, `ssh_user`, and the client subnet, and keep file mode 0600. A live SSH failure must result in Unknown/Stale telemetry, never Online.

## More robust later design

- Add a dedicated management-only WireGuard or SSTP peer, independent of the client traffic tunnel.
- Restrict access to gateway-specific source addresses and management ports.
- Maintain a local Ethernet/modem WinBox recovery path.
- Track last successful telemetry and router tunnel uptime separately.
- Avoid relying on a WireGuard address that is unavailable under the fallback SSTP transport.
