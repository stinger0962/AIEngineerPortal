"""Render reviewed helper source as an SSH script; never executes it locally."""
import hashlib
import os
from pathlib import Path
import re
import sys

DELIMITER = 'PY_PORTAL_IMAGE_STATE'
AUDIT_DELIMITER = 'PY_PORTAL_DISK_AUDIT'
# This reviewed revision may inspect production but must not switch it.
FORWARD_AUDIT_ONLY = True
# Only the uniquely identified, explicitly authorized old local image.
FORWARD_RECLAIM_ONLY = False
FORWARD_HISTORY_ONLY = True
# Read only; check capacity before creating release state or changing containers.
YANG_RESOURCE_GATE = '''free_kib=$(awk '/^MemAvailable:/ { print $2 }' /proc/meminfo)
disk_kib=$(df -Pk /opt/ai-engineer-portal | awk 'NR==2 { print $4 }')
test -n "$free_kib" && test -n "$disk_kib"
test "$free_kib" -ge 1850000 || { printf 'Not enough RAM headroom for the Portal model (%s KiB available, 1850000 required); release left unchanged.\n' "$free_kib"; exit 1; }
test "$disk_kib" -ge 6000000 || {
  printf 'Not enough disk headroom for a rollback-safe Portal release (%s KiB available, 6000000 required); release left unchanged.\\n' "$disk_kib"
  # Aggregate sizes only: no names, logs, file contents, configuration or deletion.
  if command -v timeout >/dev/null 2>&1; then
    timeout 12 docker system df 2>/dev/null |
      awk '/^(Images|Containers|Local Volumes|Build Cache)[[:space:]]+[0-9]+[[:space:]]/ {print}' || true
  fi
  {disk_audit}
  exit 1
}
echo 'Portal model capacity checks passed.'
'''


def render(action, sha, source, compose_sha256=None, disk_audit=None, audit_only=False, reclaim_only=False, history_only=False):
    if action not in ('prepare', 'prepare-auto', 'rollback') or not re.fullmatch(r'[0-9a-f]{40}', sha):
        raise ValueError('invalid request')
    if DELIMITER in source.splitlines() or (disk_audit and AUDIT_DELIMITER in disk_audit.splitlines()):
        raise ValueError('invalid source delimiter')
    if ((reclaim_only or history_only) and not audit_only) or (reclaim_only and history_only):
        raise ValueError('reclaim cannot accompany a deployment')
    if audit_only:
        if action not in ('prepare', 'prepare-auto') or not disk_audit:
            raise ValueError('invalid audit-only request')
        # Do not include the application-image capture script in this payload.
        # Fail closed regardless of the disk amount, so no later workflow step
        # (pull, switch, rollback or restart) can run for the audit revision.
        mode = (' --reclaim-portal-history' if history_only else
                ' --reclaim-approved-one' if reclaim_only else '')
        label = ('Portal authorized historical-image cleanup' if history_only else
                 'Portal authorized single-image cleanup' if reclaim_only else 'Portal read-only audit')
        return "".join([
            "#!/usr/bin/env bash\nset +x\nset -eu\n",
            "disk_kib=$(df -Pk /opt/ai-engineer-portal | awk 'NR==2 { print $4 }')\n",
            ("printf '%s: %%s KiB available, 6000000 required for release.\\n' \"$disk_kib\"\n" % label),
            "exit_code=0\n",
            "timeout 105 python3 -B - " + sha + mode + " <<'" + AUDIT_DELIMITER + "' || exit_code=$?\n",
            disk_audit.rstrip() + "\n" + AUDIT_DELIMITER + "\n",
            "printf 'Portal maintenance finished (inspection exit %s); deployment intentionally stopped.\\n' \"$exit_code\"\n",
            "exit 78\n",
        ])
    prefix = ''
    gate = ''
    if action in ('prepare', 'prepare-auto'):
        if not isinstance(compose_sha256, str) or not re.fullmatch(r'[0-9a-f]{64}', compose_sha256):
            raise ValueError('invalid compose hash')
        prefix = 'EXPECTED_COMPOSE_SHA256=' + compose_sha256 + ' '
        audit = ':'
        if disk_audit:
            audit = ("timeout 70 python3 -B - " + sha + " <<'" + AUDIT_DELIMITER + "' || true\n"
                     + disk_audit.rstrip() + '\n' + AUDIT_DELIMITER)
        gate = YANG_RESOURCE_GATE.replace('{disk_audit}', audit)
    return ('#!/usr/bin/env bash\nset +x\nset -eu\n'
            + gate + prefix + "python3 -B - " + action + " " + sha + " <<'" + DELIMITER + "'\n"
            + source.rstrip() + '\n' + DELIMITER + '\n')


def main():
    try:
        action = os.environ.get('RELEASE_ACTION', '')
        if action == 'rollback' and os.environ.get('GITHUB_REF') != 'refs/heads/main':
            raise ValueError('rollback must use main')
        source = (Path(__file__).resolve().parent / 'release-image-state.py').read_text()
        compose_sha256 = None
        if action in ('prepare', 'prepare-auto'):
            compose = Path(__file__).resolve().parents[1] / 'infra/docker-compose.prod.yml'
            compose_sha256 = hashlib.sha256(compose.read_bytes()).hexdigest()
        disk_audit = ((Path(__file__).resolve().parent / 'release-disk-audit.py').read_text()
                      if action in ('prepare', 'prepare-auto') else None)
        output = render(action, os.environ.get('RELEASE_SHA', ''), source, compose_sha256, disk_audit,
                        audit_only=FORWARD_AUDIT_ONLY and action in ('prepare', 'prepare-auto'),
                        reclaim_only=FORWARD_RECLAIM_ONLY and action in ('prepare', 'prepare-auto'),
                        history_only=FORWARD_HISTORY_ONLY and action in ('prepare', 'prepare-auto'))
    except Exception:
        print('Release helper rendering failed', file=sys.stderr)
        return 1
    sys.stdout.write(output)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
