# Security policy

This repository is **public**. Keep security-sensitive information and identifiable user data out of **all Git history**, not merely out of the latest files.

## Never commit

- Passwords, private keys, SSH identities, API tokens, certificates with private key material, `.htpasswd`, or OAuth secrets.
- Real infrastructure IPv4/IPv6 addresses, peer endpoints, subnets, management hostnames or hidden administrative URL routes.
- Live firewall or proxy files that embed private addresses or access-control policies.
- User devices, MAC addresses, private client addresses, account identities, session inventories, raw router outputs, logs, JSON reports or SQLite state.
- Data backups, service environment files, environment dumps, or shell history.

Use local environment configuration and placeholders. Do not replace a real secret with a merely encoded or lightly obfuscated value. Rotate a secret if it is ever accidentally committed, and purge the affected history following a security review.

## Authentication

Dashboard access should be protected by HTTPS and an explicit authentication boundary. Collector access must use a minimally privileged read-only identity and be restricted by network policy. Never expose a router's management port publicly to repair telemetry.

## Threat boundaries

The dashboard is a read-only observer. It must not modify routing, firewall rules, VPN peers, or authentication configuration. Health probe results are untrusted observations, not proof of end-to-end privacy or routing safety.

## Reporting security issues

Report vulnerabilities privately to the repository maintainer; do not post production infrastructure details in public issues.
