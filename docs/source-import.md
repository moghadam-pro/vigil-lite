# Importing the complete deployed source safely

## Current source-of-truth boundary

The public repository now includes a reviewed and sanitized implementation of these components, based on the private source archive received on November 29, 2026. **Production itself has not yet been updated.** The original private files reviewed were:

- `/opt/vigil-lite/server.py`, templates, JS/CSS, and frontend assets;
- `/usr/local/sbin/vigil-device-collector.py`;
- `/usr/local/sbin/vigil-egress-collector.py`;
- `/usr/local/sbin/vigil-history-collector.py`;
- the Pro application, its dependencies, service unit, and proxy location.

The audited source files have now been imported. Do not copy a production database, secrets, or private network configuration into the public repository. Subsequent updates should use the reviewed deploy process.

## Safe extraction process

1. Make an encrypted, private backup of the server paths.
2. Identify file types without displaying secrets:
   ```bash
   find /opt/vigil-lite -type f -printf '%P\n' | sort
   systemctl list-unit-files | grep -Ei 'vigil|pro'
   ```
3. In an isolated staging directory, copy **application source only**, not state, authentication files, cache, database, certificates, or deployment overrides.
4. Run secret detection and manually audit every source file for:
   - public and private IPs;
   - SSH destinations, usernames, keys, or passwords;
   - cert paths, proxy/admin route prefixes, and access tokens;
   - client MACs, names, email, hostnames, session IDs, and logs;
   - environment dumps, credential-bearing shell history.
5. Replace infrastructure addresses with configurable **environment variables**. For expected egress IPs, load expectations from a private file, rather than committing redacted values that silently break probes.
6. Add sample configuration containing placeholders only; verify application starts with fixtures.
7. Check the complete staged diff and Git history *before* public push.
8. Import the verified files through a reviewed pull request. Never push the private backup to Git, even temporarily.

## Pro discovery checklist

Search systemd units, on-disk application directories, and Nginx server/location mappings. Determine whether Pro is a separate process, a route of the Lite backend, or a static frontend. Compare working Lite URL mapping with failing Pro mapping using sanitized HTTP status results. Restore both entrypoints and their authentication separately.

## Publication safeguards

`git diff --cached --check` is not a secret scanner. Use `gitleaks` or an equivalent tool plus a human review, especially because **public Git history retains deleted secrets**.

The GitHub repository About description and topics must be set using the repository settings UI or an authorized repository-administration API. They cannot be inferred from README content.
