"""Read-only annotation for the Portal deployment's disk gate.

Never runs cleanup. Reads only bounded image metadata and verified rollback
records. Unknown or malformed inventory yields no proposed candidates.
"""
from decimal import Decimal
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys

APP = Path('/opt/ai-engineer-portal')
STATE = Path('/opt/ai-engineer-portal-release-state')
REPOS = {'ghcr.io/stinger0962/aiengineerportal/frontend',
         'ghcr.io/stinger0962/aiengineerportal/backend'}
IMAGE = re.compile(r'sha256:[a-f0-9]{64}\Z')
SHA = re.compile(r'[a-f0-9]{40}\Z')
DOCKER = ['docker', '--host', 'unix:///var/run/docker.sock']
BASE_ENV = {'PATH': '/usr/bin:/bin', 'LANG': 'C.UTF-8'}
FLOOR = 6_000_000


def command(args, *, timeout=12):
    if type(timeout) is not int or not 1 <= timeout <= 25:
        raise ValueError("invalid Docker command timeout")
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


def main():
    try:
        if len(sys.argv) != 2 or not SHA.fullmatch(sys.argv[1]):
            raise ValueError('invalid requested release')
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
