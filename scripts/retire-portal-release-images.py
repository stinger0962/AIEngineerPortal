"""Retire superseded CI-managed Portal images after the exact release is healthy.

Unmarked images are excluded except the exact pinned migration release. Only the fixed local
daemon is used. Never prune or remove containers, volumes, or registry versions.
"""
import json
from contextlib import contextmanager
import fcntl
import os
import shutil
import sys
import time
from pathlib import Path

import importlib.util


ROOT = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location('audit', ROOT / 'release-disk-audit.py')
AUDIT = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(AUDIT)
SPEC = importlib.util.spec_from_file_location('release_state', ROOT / 'release-image-state.py')
STATE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(STATE)
PREFIX = 'ghcr.io/stinger0962/aiengineerportal/'
MARKER = 'cc.leipan.portal.retention'
POLICY = 'ephemeral-v1'
REVISION = 'org.opencontainers.image.revision'
COMPONENT = 'cc.leipan.portal.component'
SERVICES = ('backend', 'frontend')
# The one already-live release before the new label policy. Both exact digest
# pins came from its successful deploy; no other unmarked image is eligible.
PRE_POLICY_RELEASE = '98608997a37748fbf013776e3f5e9920610ed916'
PRE_POLICY_DIGESTS = {
    'frontend': 'sha256:76a2d1d696020fb6406d9cc517e4f040836ef6c81ded34c7b5c7e5bca912e5b3',
    'backend': 'sha256:972a4f2d1ebd403f3501e5c6ae48f778d066f37b18a7d1de9e9a5b7cc776d93b',
}
IMAGE_INFO = '{{json .Id}} {{json .RepoTags}} {{json .Config.Labels}}'
LIVE_INFO = '{{json .Image}} {{json .State.Status}} {{json .State.Health.Status}} {{json .Config.Labels}}'


def fields(tokens):
    # Decode consecutive JSON fields (labels may themselves contain spaces).
    rest = tokens.lstrip()
    out = []
    decoder = json.JSONDecoder()
    while rest:
        item, end = decoder.raw_decode(rest)
        out.append(item)
        rest = rest[end:].lstrip()
    return out


def inspect_image(ref):
    image, aliases, labels = fields(AUDIT.command(['image', 'inspect', '--format', IMAGE_INFO, ref]))
    if not AUDIT.IMAGE.fullmatch(image) or type(aliases) is not list:
        raise ValueError('unrecognized image')
    return image, aliases, labels or {}


def managed(labels, service, sha):
    return (labels.get(MARKER) == POLICY and labels.get(REVISION) == sha
            and labels.get(COMPONENT) == service)


def retireable(ref, labels, service, sha):
    if managed(labels, service, sha):
        return True
    if sha != PRE_POLICY_RELEASE or service not in PRE_POLICY_DIGESTS or MARKER in labels:
        return False
    if ref != PREFIX + service + ':' + sha:
        return False
    digests = json.loads(AUDIT.command(['image','inspect','--format','{{json .RepoDigests}}',ref]))
    expected = PREFIX + service + '@' + PRE_POLICY_DIGESTS[service]
    return type(digests) is list and expected in digests


def healthy_release(sha):
    result = set()
    for service in SERVICES:
        ref = PREFIX + service + ':' + sha
        expected, _, meta = inspect_image(ref)
        if not managed(meta, service, sha):
            raise ValueError('current release label mismatch')
        actual, status, health, labels = fields(AUDIT.command(
            ['container', 'inspect', '--format', LIVE_INFO, f'infra-{service}-1']))
        if (actual != expected or labels.get('com.docker.compose.project') != 'infra'
                or labels.get('com.docker.compose.service') != service):
            raise ValueError('current containers do not match release')
        if status != 'running' or health != 'healthy':
            return None
        result.add(actual)
    if len(result) != len(SERVICES):
        raise ValueError('components unexpectedly share an identity')
    return result



def legacy_backend_identity(ref, image):
    """Use the exact previously downloaded backend manifest index if detailed inspect fails."""
    repo = PREFIX + 'backend'
    if ref != repo + ':' + PRE_POLICY_RELEASE or image != PRE_POLICY_DIGESTS['backend']:
        return False
    # Unlike the scoped candidate scan, the full local alias table proves no
    # other repository or local tag points at this identical index digest.
    listing = AUDIT.command(['image','ls','-a','--no-trunc','--format','{{.Repository}}\t{{.Tag}}\t{{.ID}}'])
    local = AUDIT.tag_map(listing)
    return local.get(image) == {(repo, PRE_POLICY_RELEASE)} and not any(
        (repo, PRE_POLICY_RELEASE) in tags for other, tags in local.items() if other != image
    )


def eligible(sha, active, progress=None):
    if progress is None:
        progress = {}
    refs = []
    progress["stage"] = "portal_reference_inventory"
    # Ask only for Portal release references, then recheck the full alias set
    # with image inspect before authorizing a removal.
    rows = {}
    for service in SERVICES:
        wanted = PREFIX + service
        output = AUDIT.command(['image','ls','--no-trunc','--filter','reference='+wanted+':*',
                                '--format','{{.Repository}}\t{{.Tag}}\t{{.ID}}'])
        for line in output.splitlines():
            parts = line.split('\t')
            if len(parts) != 3:
                progress["stage"] = "portal_reference_row"
                raise ValueError('unexpected reference output')
            repo, tag, image = parts
            if repo != wanted or tag == sha or not AUDIT.SHA.fullmatch(tag):
                continue
            if not AUDIT.IMAGE.fullmatch(image):
                progress["stage"] = "portal_reference_identity"
                raise ValueError('unexpected identity output')
            ref = repo + ':' + tag
            prior = rows.setdefault(ref, image)
            if prior != image:
                progress["stage"] = "portal_reference_ambiguity"
                raise ValueError('reference reported with multiple identities')
    progress["stage"] = "portal_candidate_count"
    if len(rows) > 24:
        raise ValueError('unexpected number of prior Portal tags')
    deferred = 0
    for ref, image in rows.items():
        if image in active:
            continue
        service, tag = ref[len(PREFIX):].split(':')
        try:
            actual, repo_tags, meta = inspect_image(ref)
            if actual != image or repo_tags != [ref]:
                continue
            if retireable(ref, meta, service, tag):
                refs.append((ref, image, False))
            elif tag == PRE_POLICY_RELEASE or MARKER in meta:
                deferred += 1
                print(f'Portal retention: protected {service}:{tag} (ownership mismatch).', flush=True)
        except Exception as exc:
            try:
                pinned = legacy_backend_identity(ref, image)
            except Exception:
                pinned = False
            if not pinned and ref == PREFIX + 'backend:' + PRE_POLICY_RELEASE:
                reason = ('complete alias inventory did not confirm a unique local tag'
                          if image == PRE_POLICY_DIGESTS['backend']
                          else 'local image ID differs from the published manifest index')
                print(f'Portal retention: legacy verification did not pass ({reason}).', flush=True)
            if pinned:
                refs.append((ref, image, True))
                print(f'Portal retention: verified legacy backend:{tag} by exact index and complete alias inventory.', flush=True)
                continue
            deferred += 1
            print(f'Portal retention: protected {service}:{tag} (metadata '
                  f'{STATE.failure_category(exc)}).', flush=True)
    if len(refs) > 12:
        raise ValueError('unexpected number of prior images')
    progress["deferred"] = deferred
    return sorted(refs)

@contextmanager
def existing_lock():
    # Coordinate with the previous workflow when a lock already exists. On
    # fresh hosts take an inode lock on the app directory: no new state file.
    # The release workflow also serializes deployment and retirement together.
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    try:
        private = STATE.state_directory(create=False)
        fd = os.open(private / '.lock', flags)
        try:
            STATE.check_private(os.fstat(fd))
        except Exception:
            os.close(fd)
            raise
    except FileNotFoundError:
        if STATE.APP.resolve() != STATE.APP:
            raise ValueError('unexpected application directory')
        fd = os.open(STATE.APP, flags | os.O_DIRECTORY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    finally:
        os.close(fd)


def retire(sha, progress=None):
    if progress is None:
        progress = {}
    progress["stage"] = "release_checkout"
    progress["removed"] = 0
    if not AUDIT.SHA.fullmatch(sha):
        raise ValueError('invalid release')
    if STATE.command(['git','--no-optional-locks','-C',str(STATE.APP),'rev-parse','HEAD']) != sha:
        raise ValueError('not deployed release checkout')
    progress["stage"] = "release_lock"
    with existing_lock():
        progress["stage"] = "live_images"
        for attempt in range(7):
            live = healthy_release(sha)
            if live:
                break
            if attempt < 6:
                time.sleep(10)
        if not live:
            raise ValueError('release not healthy')
        progress["stage"] = "container_inventory"
        attached = AUDIT.container_images()
        if not live <= attached:
            raise ValueError('running identity was unstable')
        progress["stage"] = "eligible_images"
        candidates = eligible(sha, attached, progress)
        before = shutil.disk_usage(STATE.APP).free // 1024
        for ref, expected, from_legacy_index in candidates:
            progress["stage"] = "pre_removal_verification"
            if from_legacy_index:
                known = legacy_backend_identity(ref, expected)
            else:
                image, aliases, meta = inspect_image(ref)
                service, tag = ref[len(PREFIX):].split(':')
                known = image == expected and aliases == [ref] and retireable(ref, meta, service, tag)
            if not known or healthy_release(sha) != live or expected in AUDIT.container_images():
                raise ValueError('candidate or release changed')
            progress["stage"] = "bounded_removal"
            AUDIT.command(['image', 'rm', '--no-prune', ref], timeout=25)
            progress["removed"] += 1
        progress["stage"] = "disk_measurement"
        after = shutil.disk_usage(STATE.APP).free // 1024
        print(f'Portal retention: {len(candidates)} superseded managed references retired; '
              f'available before/after {before}/{after} KiB; '
              f'{progress["deferred"]} candidate(s) deferred.')
    return 1 if progress["deferred"] else 0


def main():
    progress = {"stage": "request", "removed": 0}
    try:
        if len(sys.argv) != 2:
            raise ValueError('invalid request')
        return retire(sys.argv[1], progress)
    except Exception as exc:
        print(f"Portal retention: stopped at {progress['stage']} ({STATE.failure_category(exc)}); "
              f"{progress['removed']} removals confirmed. No broader cleanup attempted.")
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
