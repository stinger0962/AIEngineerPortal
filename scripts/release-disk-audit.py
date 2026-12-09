"""Read-only annotation for the Portal deployment's disk gate.

Never runs cleanup. Reads only bounded image metadata and verified rollback
records. Unknown or malformed inventory yields no proposed candidates.
"""
from contextlib import contextmanager
from decimal import Decimal
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import shutil
import urllib.parse
import urllib.request
import subprocess
import sys
import time

APP = Path('/opt/ai-engineer-portal')
STATE = Path('/opt/ai-engineer-portal-release-state')
REPOS = {'ghcr.io/stinger0962/aiengineerportal/frontend',
         'ghcr.io/stinger0962/aiengineerportal/backend'}
IMAGE = re.compile(r'sha256:[a-f0-9]{64}\Z')
SHA = re.compile(r'[a-f0-9]{40}\Z')
DOCKER = ['docker', '--host', 'unix:///var/run/docker.sock']
BASE_ENV = {'PATH': '/usr/bin:/bin', 'LANG': 'C.UTF-8'}
FLOOR = 6_000_000
ONLY_REPO = 'ghcr.io/stinger0962/aiengineerportal/frontend'
ONLY_RELEASE = 'b708a8a0e9295fbca27120591d24da1579964db3'
ONLY_IMAGE = 'sha256:62f1de7fe04d3885552844e05519a5ed53aab502091abd83e87cda9d2b440c7d'
ONLY_AMD64_MANIFEST = 'sha256:d3cb13211a14b1e667609fe2075199f42418ac6c380e5135f091f6a5ac3cc1c7'
ONLY_AMD64_CONFIG = 'sha256:27edefd29d32dee9b50162c2c6db516d5178f37e86e583e9fa9684584a6fbe68'
REGISTRY = 'https://ghcr.io'
REGISTRY_NAME = 'stinger0962/aiengineerportal/frontend'


def command(args, timeout=12):
    result = subprocess.run(DOCKER + args, check=True, text=True,
                            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            timeout=timeout, env=BASE_ENV)
    if len(result.stdout) > 1_000_000:
        raise ValueError('oversize')
    return result.stdout.strip()


def private(info, directory=False):
    kind = stat.S_ISDIR if directory else stat.S_ISREG
    if info.st_uid != os.geteuid() or info.st_mode & 0o077 or not kind(info.st_mode):
        raise ValueError('unsafe state')


def rollback_images(state=STATE):
    private(state.lstat(), directory=True)
    if state.parent.resolve() != state.parent:
        raise ValueError('unexpected state directory')
    paths = sorted(state.glob('*.json'))
    if not paths or len(paths) > 512:
        raise ValueError('unknown records')
    result = set()
    for path in paths:
        if not SHA.fullmatch(path.stem):
            raise ValueError('invalid record name')
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, 'r', encoding='utf-8') as f:
            private(os.fstat(f.fileno()))
            text = f.read(4097)
        if len(text) > 4096:
            raise ValueError('invalid length')
        entry = json.loads(text)
        if (type(entry) is not dict or entry.get('version') != 1 or entry.get('candidate_sha') != path.stem
                or not SHA.fullmatch(entry.get('previous_sha', ''))
                or not re.fullmatch(r'[a-f0-9]{64}', entry.get('compose_sha256', ''))):
            raise ValueError('invalid record')
        images = entry.get('images')
        if type(images) is not dict or set(images) != {'frontend', 'backend'} or not all(
                isinstance(k, str) and IMAGE.fullmatch(k) for k in images.values()):
            raise ValueError('invalid rollback references')
        result.update(images.values())
    return result, len(paths)


def container_images():
    ids = command(['ps', '-aq', '--no-trunc']).splitlines()
    if not ids or len(ids) > 160 or not all(re.fullmatch(r'[a-f0-9]{64}', c) for c in ids):
        raise ValueError('unknown containers')
    raw = command(['container', 'inspect', '--format', '{{.Image}}', *ids]).splitlines()
    if len(raw) != len(ids) or not all(IMAGE.fullmatch(i) for i in raw):
        raise ValueError('unknown container images')
    return set(raw)


def tag_map(text):
    result = {}
    for line in text.splitlines():
        fields = line.split('\t')
        if len(fields) != 3 or not IMAGE.fullmatch(fields[2]):
            raise ValueError('unknown alias metadata')
        repo, tag, image_id = fields
        result.setdefault(image_id, set()).add((repo, tag))
    if not result:
        raise ValueError('missing images')
    return result


def decimal_bytes(value):
    m = re.fullmatch(r'(\d+(?:\.\d+)?)\s*(B|kB|KB|MB|GB|TB)', value)
    if not m:
        return None
    scale = {'B':1, 'kB':1000, 'KB':1000, 'MB':1000**2, 'GB':1000**3, 'TB':1000**4}
    return int(Decimal(m[1]) * scale[m[2]])


def unique_report(text):
    matching = False
    result = {}
    for line in text.splitlines():
        if line.strip() == 'Images space usage:':
            matching = True
            continue
        if not matching:
            continue
        if line.strip().endswith('space usage:'):
            break
        fields = re.split(r'\s{2,}', line.strip())
        if len(fields)!=8 or fields[0] not in REPOS or not SHA.fullmatch(fields[1]):
            continue
        repo, tag, short, _, _, _, unique, containers = fields
        value = decimal_bytes(unique)
        if value is not None and containers == '0' and re.fullmatch(r'[a-f0-9]{12,64}', short):
            result[(repo,tag,short)] = value
    return result


def propose(tags, protected, unique, candidate_sha):
    out = []
    for image, aliases in tags.items():
        if image in protected or len(aliases) != 1:
            continue
        repo, tag = next(iter(aliases))
        if repo not in REPOS or not SHA.fullmatch(tag) or tag == candidate_sha:
            continue
        match = [size for (found_repo,found_tag,short),size in unique.items()
                 if (repo,tag) == (found_repo,found_tag) and image[7:].startswith(short)
                 and sum(other[7:].startswith(short) for other in tags) == 1]
        if len(match) == 1 and match[0] > 0:
            out.append({'component':repo.rsplit('/',1)[1], 'release':tag, 'image':image,
                        'approx_unique_bytes':match[0]})
    return sorted(out,key=lambda x:(-x['approx_unique_bytes'], x['release']))[:12]


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def registry_config(ref, verify_index=False):
    # No saved credentials, no pull or image download. No redirect, secret logging
    # or state change. Only compare the manifest configuration for the exact tag.
    opener = urllib.request.build_opener(NoRedirect())

    def get(path, headers=None, expected_digest=None):
        req = urllib.request.Request(REGISTRY + path, headers=headers or {})
        with opener.open(req, timeout=7) as reply:
            body = reply.read(131073)
            header_digest = reply.headers.get('Docker-Content-Digest') if expected_digest else None
        if expected_digest and (('sha256:' + hashlib.sha256(body).hexdigest() != expected_digest)
                                or header_digest not in (None, expected_digest)):
            raise ValueError('registry digest mismatch')
        if len(body) > 131072:
            raise ValueError('invalid manifest')
        return json.loads(body)

    if ref != ONLY_RELEASE:
        raise ValueError('invalid registry tag')
    args = urllib.parse.urlencode({'scope': 'repository:' + REGISTRY_NAME + ':pull'})
    token = get('/token?' + args)['token']
    if not isinstance(token, str) or not (1 <= len(token) <= 4096) or not re.fullmatch(r'[A-Za-z0-9_.=+/-]+', token):
        raise ValueError('invalid registry token')
    headers = {
        'Authorization': 'Bearer ' + token,
        'Accept': ', '.join(('application/vnd.oci.image.index.v1+json',
                            'application/vnd.oci.image.manifest.v1+json',
                            'application/vnd.docker.distribution.manifest.list.v2+json',
                            'application/vnd.docker.distribution.manifest.v2+json')),
    }
    prefix = '/v2/' + REGISTRY_NAME + '/manifests/'
    manifest = get(prefix + ref, headers, ONLY_IMAGE if verify_index else None)
    if 'manifests' in manifest:
        entries = [x for x in manifest['manifests'] if x.get('platform', {}).get('os') == 'linux'
                   and x.get('platform', {}).get('architecture') == 'amd64']
        if len(entries) != 1 or not IMAGE.fullmatch(entries[0].get('digest', '')):
            raise ValueError('ambiguous platform')
        platform_digest = entries[0]['digest']
        if verify_index and platform_digest != ONLY_AMD64_MANIFEST:
            raise ValueError('unexpected verified platform')
        manifest = get(prefix + platform_digest, headers, platform_digest if verify_index else None)
    elif verify_index:
        raise ValueError('verified image should be an index')
    digest = manifest.get('config', {}).get('digest', '')
    if not IMAGE.fullmatch(digest):
        raise ValueError('invalid config')
    return digest


@contextmanager
def existing_deployment_lock():
    # Reuse the established lock without creating or changing its file.
    private(STATE.lstat(), directory=True)
    fd = os.open(STATE/'.lock', os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'r') as f:
        private(os.fstat(f.fileno()))
        fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            yield
        finally:
            fcntl.flock(f.fileno(), fcntl.LOCK_UN)


def reclaim_one(candidate_sha):
    stage = 'capacity'
    try:
        before = shutil.disk_usage(APP).free // 1024
        if before >= FLOOR:
            print('Portal image reclaim: unnecessary; no deletion performed.')
            return
        stage = 'filesystem'
        root = Path(command(['info', '--format', '{{.DockerRootDir}}']))
        if not root.is_absolute() or root.stat().st_dev != APP.stat().st_dev:
            raise ValueError('different filesystem')
        stage = 'registry'
        if registry_config(ONLY_RELEASE) != ONLY_IMAGE:
            raise ValueError('registry mismatch')
        with existing_deployment_lock():
            stage = 'protected images'
            rollback, _ = rollback_images()
            attached = container_images()
            tags = tag_map(command(['image','ls','--no-trunc','--format','{{.Repository}}\t{{.Tag}}\t{{.ID}}']))
            allowed = propose(tags, rollback|attached, unique_report(command(['system','df','-v'])), candidate_sha)
            if not any(x['image']==ONLY_IMAGE and x['release']==ONLY_RELEASE and x['component']=='frontend' for x in allowed):
                raise ValueError('not unreferenced')
            # Check again immediately before a single unforced deletion. Docker also
            # refuses the removal of an in-use image when --force isn't supplied.
            ref = ONLY_REPO + ':' + ONLY_RELEASE
            if command(['image','inspect','--format','{{.Id}}',ref]) != ONLY_IMAGE:
                raise ValueError('local tag changed')
            if ONLY_IMAGE in container_images():
                raise ValueError('container now references image')
            if shutil.disk_usage(APP).free // 1024 >= FLOOR:
                print('Portal image reclaim: capacity recovered; no deletion performed.')
                return
            stage = 'single delete'
            command(['image','rm',ref],timeout=35)
        stage = 'verify free space'
        print('Portal image reclaim: removed one approved local frontend tag; before %d KiB, after %d KiB.'
              % (before,shutil.disk_usage(APP).free // 1024))
    except Exception:
        if stage in ('single delete','verify free space'):
            print('Portal image reclaim: could not confirm final state; no other deletion was attempted.')
        else:
            print('Portal image reclaim: stopped before deletion at ' + stage + '.')



def portal_live_images():
    live = set()
    for component in ('backend', 'frontend'):
        name = 'infra-' + component + '-1'
        template = ('{{.Image}}\t{{.State.Status}}\t{{.State.Health.Status}}'
                    '\t{{index .Config.Labels "com.docker.compose.project"}}'
                    '\t{{index .Config.Labels "com.docker.compose.service"}}')
        image, status, health, project, service = command(
            ['container', 'inspect', '--format', template, name]).split('\t')
        if (not IMAGE.fullmatch(image) or status != 'running' or health != 'healthy'
                or project != 'infra' or service != component):
            raise ValueError('current Portal service not verified')
        if command(['image','inspect','--format','{{.Id}}','infra-'+component+':latest']) != image:
            raise ValueError('current Portal alias not verified')
        live.add(image)
    return live


def local_tags(image):
    raw = command(['image', 'inspect', '--format', '{{json .RepoTags}}', image])
    tags = json.loads(raw)
    if not isinstance(tags, list) or not all(isinstance(tag, str) for tag in tags):
        raise ValueError('invalid repository tags')
    return tags


def historical_images(tags, protected, candidate_sha, unique):
    """Only unambiguous past release tags from the two Portal repositories."""
    result = []
    for image, aliases in tags.items():
        if image in protected or len(aliases) != 1:
            continue
        repo, tag = next(iter(aliases))
        if repo not in REPOS or not SHA.fullmatch(tag) or tag == candidate_sha:
            continue
        # Sort larger evidence-backed recoveries first; virtual sizes are not summed.
        sizes = [sz for (name, rev, short), sz in unique.items() if
                 name == repo and rev == tag and image[7:].startswith(short)]
        result.append((max(sizes, default=0), repo, tag, image))
    if len(result) > 32:
        raise ValueError('unexpected size of historical image inventory')
    return sorted(result, key=lambda i: (-i[0], i[1], i[2]))


def reclaim_history(candidate_sha):
    # The owner's later authorization covers old, unattached Portal releases
    # including those merely recorded for rollback. Never remove records or
    # assets outside the two Portal image repositories.
    finished = 0
    skipped_special = 0
    stage = 'filesystem'
    start = time.monotonic()
    try:
        before = shutil.disk_usage(APP).free // 1024
        root = Path(command(['info', '--format', '{{.DockerRootDir}}']))
        if not root.is_absolute() or root.stat().st_dev != APP.stat().st_dev:
            raise ValueError('different filesystem')
        stage = 'inventory'
        with existing_deployment_lock():
            live = portal_live_images()
            attached = container_images()
            if not live <= attached:
                raise ValueError('current Portal images not found in all-container scan')
            tags = tag_map(command(['image','ls','--no-trunc','--format','{{.Repository}}\t{{.Tag}}\t{{.ID}}']))
            unique = unique_report(command(['system','df','-v']))
            plan = historical_images(tags, attached, candidate_sha, unique)
            print(f'Portal history cleanup: {len(plan)} unambiguous historical Portal references, '
                  f'{len(attached)} image IDs protected by containers.', flush=True)
            for _, repo, tag, image in plan:
                if time.monotonic() - start >= 70:
                    break
                stage = 'pre-removal verification'
                ref = repo + ':' + tag
                if ref == ONLY_REPO + ':' + ONLY_RELEASE or image == ONLY_IMAGE:
                    # Exact image restored in disposable GitHub CI. With the
                    # containerd store Docker's .Id is the manifest index, not
                    # the amd64 configuration. Verify both identities now.
                    try:
                        digests = json.loads(command(
                            ['image', 'inspect', '--format', '{{json .RepoDigests}}', ref]))
                        if (ref != ONLY_REPO + ':' + ONLY_RELEASE or image != ONLY_IMAGE
                                or type(digests) is not list or ONLY_REPO+'@'+ONLY_IMAGE not in digests
                                or registry_config(tag, verify_index=True) != ONLY_AMD64_CONFIG):
                            raise ValueError('candidate identity mismatch')
                    except Exception:
                        skipped_special += 1
                        print('Portal history cleanup: pinned recovery verification did not pass; '
                              'leaving this one image untouched.', flush=True)
                        continue
                if (portal_live_images() != live or image in container_images()
                        or command(['image','inspect','--format','{{.Id}}',ref]) != image
                        or local_tags(image) != [ref]):
                    raise ValueError('protection state changed')
                stage = 'single unforced removal'
                command(['image','rm','--no-prune',ref], timeout=20)
                finished += 1
                print(f'Portal history cleanup: removed {ref}.', flush=True)
        print(f'Portal history cleanup: removed {finished}; remaining eligible {len(plan)-finished}; '
              f'special verification pending {skipped_special}; disk before/after {before}/'
              f'{shutil.disk_usage(APP).free // 1024} KiB.', flush=True)
    except Exception:
        print(f'Portal history cleanup: stopped at {stage}; {finished} removals confirmed by this run. '
              'Read current state before any further action.', flush=True)


def main():
    try:
        if len(sys.argv) not in (2,3) or not SHA.fullmatch(sys.argv[1]):
            raise ValueError('invalid requested release')
        if len(sys.argv) == 3:
            if sys.argv[2] == '--reclaim-portal-history':
                return reclaim_history(sys.argv[1])
            if sys.argv[2] != '--reclaim-approved-one':
                raise ValueError('invalid reclaim action')
            return reclaim_one(sys.argv[1])
        root = Path(command(['info', '--format', '{{.DockerRootDir}}']))
        if not root.is_absolute() or root.stat().st_dev != APP.stat().st_dev:
            print('Portal disk audit: Docker and application filesystems could not be confirmed identical.')
            return
        rollback, count = rollback_images()
        active = container_images()
        tags = tag_map(command(['image','ls','--no-trunc','--format','{{.Repository}}\t{{.Tag}}\t{{.ID}}']))
        candidates = propose(tags, rollback | active, unique_report(command(['system','df','-v'])), sys.argv[1])
        print('Portal disk audit: '+json.dumps({'rollback_records':count, 'protected_images':len(rollback | active),
            'candidate_images':candidates,'approx_unique_bytes':sum(c['approx_unique_bytes'] for c in candidates)}))
    except Exception:
        print('Portal disk audit: no evidence-backed candidates; nothing was changed.')


if __name__ == '__main__':
    main()
