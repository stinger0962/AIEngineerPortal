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


def eligible(sha, active):
    refs = []
    rows = AUDIT.tag_map(AUDIT.command(
        ['image','ls','--no-trunc','--format','{{.Repository}}\t{{.Tag}}\t{{.ID}}']))
    for image, aliases in rows.items():
        if image in active or len(aliases) != 1:
            continue
        repo, tag = next(iter(aliases))
        if repo not in {PREFIX+s for s in SERVICES} or tag == sha or not AUDIT.SHA.fullmatch(tag):
            continue
        ref = repo + ':' + tag
        actual, repo_tags, meta = inspect_image(ref)
        if actual == image and repo_tags == [ref] and retireable(ref, meta, repo.rsplit('/',1)[-1], tag):
            refs.append((ref, image))
    if len(refs) > 12:
        raise ValueError('unexpected number of prior images')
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
        candidates = eligible(sha, attached)
        before = shutil.disk_usage(STATE.APP).free // 1024
        for ref, expected in candidates:
            progress["stage"] = "pre_removal_verification"
            image, aliases, meta = inspect_image(ref)
            service, tag = ref[len(PREFIX):].split(':')
            if (image != expected or aliases != [ref] or not retireable(ref, meta, service, tag)
                    or healthy_release(sha) != live or expected in AUDIT.container_images()):
                raise ValueError('candidate or release changed')
            progress["stage"] = "bounded_removal"
            AUDIT.command(['image', 'rm', '--no-prune', ref], timeout=25)
            progress["removed"] += 1
        progress["stage"] = "disk_measurement"
        after = shutil.disk_usage(STATE.APP).free // 1024
        print(f'Portal retention: {len(candidates)} superseded managed references retired; '
              f'available before/after {before}/{after} KiB.')
    return 0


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
