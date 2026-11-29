#!/usr/bin/env bash
# Deploy only audited Vigil Lite source. Never copy secrets or modify VPN routing.
set -Eeuo pipefail
umask 077
REPO=https://github.com/moghadam-pro/vigil-lite.git
REF="${VIGIL_REF:-main}"
MODE="${1:---check}"
ROOT=/opt/vigil-lite
COLLECTORS=/usr/local/sbin
BACKUPS=/var/backups/vigil-lite

case "$MODE" in --check|--apply) ;; *) echo "Use: --check or --apply" >&2; exit 2 ;; esac
[[ "$EUID" == 0 ]] || { echo "Run using sudo" >&2; exit 1; }
for cmd in git python3 systemctl flock mktemp; do command -v "$cmd" >/dev/null || exit 1; done
[[ -f "$ROOT/server.py" ]] || { echo "Lite production source not found"; exit 1; }
exec 9>/run/vigil-lite-deploy.lock
flock -n 9 || { echo "Another deployment is in progress"; exit 1; }
STAGING="$(mktemp -d)"
BACKUP=""
CHANGED=0
cleanup() { rm -rf "$STAGING"; }
rollback() {
  local result=$?
  trap - ERR
  if [[ "$CHANGED" == 1 && -n "$BACKUP" ]]; then
    echo "Deployment failed; restoring backup: $BACKUP" >&2
    for f in server.py index.html lite.html; do
      [[ ! -f "$BACKUP/lite/$f" ]] || cp -a "$BACKUP/lite/$f" "$ROOT/$f"
    done
    for f in vigil-device-collector.py vigil-egress-collector.py vigil-history-collector.py; do
      [[ ! -f "$BACKUP/collectors/$f" ]] || cp -a "$BACKUP/collectors/$f" "$COLLECTORS/$f"
    done
    systemctl restart vigil-lite.service || true
  fi
  cleanup
  exit "$result"
}
trap rollback ERR
trap cleanup EXIT

echo "=== RETRIEVE VERIFIED PUBLIC REPO ==="
git clone -q --depth 1 --no-checkout "$REPO" "$STAGING/repo"
git -C "$STAGING/repo" fetch -q --depth 1 origin "$REF"
git -C "$STAGING/repo" -c advice.detachedHead=false checkout -q --detach FETCH_HEAD
SHA="$(git -C "$STAGING/repo" rev-parse HEAD)"
SRC="$STAGING/repo/app/lite"
CBASE="$STAGING/repo/app/collectors"
echo "Commit: $SHA"
# Required-file gate: documentation-only repo MUST NOT deploy.
for f in "$SRC/server.py" "$SRC/index.html" "$SRC/lite.html" \
 "$CBASE/vigil-device-collector.py" "$CBASE/vigil-egress-collector.py" \
 "$CBASE/vigil-history-collector.py"; do
  [[ -f "$f" && ! -L "$f" ]] || {
    echo "NOT DEPLOYABLE: missing $f (full production source not imported)." >&2
    echo "No production changes made." >&2
    exit 3
  }
done
for f in "$SRC/server.py" "$CBASE/"*.py; do
  python3 - "$f" <<'PY'
import ast,sys
with open(sys.argv[1],encoding="utf-8") as file:
    ast.parse(file.read(),filename=sys.argv[1])
PY
done
echo "Validated: Lite server, two HTML entrypoints, three collectors."
echo "=== PRIVATE CONFIG PRECHECK ==="
for cfg in /etc/vigil-lite/device-collector.json /etc/vigil-lite/egress-regions.json; do
  if [[ ! -s "$cfg" ]]; then
    echo "NOT DEPLOYABLE: missing private config $cfg" >&2
    echo "Before deploying, run the reviewed scripts/bootstrap-private-config.py on the server while old code is still in place." >&2
    exit 4
  fi
  python3 -m json.tool "$cfg" >/dev/null
done
echo "Will not modify: config, secrets, database, nginx, WireGuard, SSTP, router or routing rules."
if [[ "$MODE" == --check ]]; then
  echo "DRY RUN ONLY: no production changes."
  exit 0
fi
[[ -t 0 ]] || { echo "Interactive terminal required" >&2; exit 1; }
printf 'Deploy commit %s? Type DEPLOY: ' "$SHA"
read -r answer
[[ "$answer" == DEPLOY ]] || { echo "Cancelled"; exit 0; }

mkdir -p "$BACKUPS"
BACKUP="$BACKUPS/$(date -u +%Y%m%dT%H%M%SZ)-$(git -C "$STAGING/repo" rev-parse --short HEAD)"
mkdir -p "$BACKUP/lite" "$BACKUP/collectors"
for f in server.py index.html lite.html; do
  [[ ! -f "$ROOT/$f" ]] || cp -a "$ROOT/$f" "$BACKUP/lite/$f"
done
for f in vigil-device-collector.py vigil-egress-collector.py vigil-history-collector.py; do
  [[ ! -f "$COLLECTORS/$f" ]] || cp -a "$COLLECTORS/$f" "$BACKUP/collectors/$f"
done
CHANGED=1
for f in server.py index.html lite.html; do
  target="$ROOT/$f"
  tmp="$(mktemp "$ROOT/.vigil-release.XXXXXXXX")"
  cp "$SRC/$f" "$tmp"
  chmod --reference="$target" "$tmp"
  chown --reference="$target" "$tmp"
  mv -f "$tmp" "$target"
done
for f in vigil-device-collector.py vigil-egress-collector.py vigil-history-collector.py; do
  target="$COLLECTORS/$f"
  tmp="$(mktemp "$COLLECTORS/.vigil-release.XXXXXXXX")"
  cp "$CBASE/$f" "$tmp"
  if [[ -e "$target" ]]; then
    chmod --reference="$target" "$tmp"
    chown --reference="$target" "$tmp"
  else
    chmod 0755 "$tmp"
  fi
  mv -f "$tmp" "$target"
done
systemctl restart vigil-lite.service
systemctl is-active --quiet vigil-lite.service
sleep 2
systemctl is-active --quiet vigil-lite.service
CHANGED=0
echo "SUCCESS: $SHA"
echo "Private backup: $BACKUP"
echo "Verify app functionality and fresh collector data. Pro deployment is not supported yet."
