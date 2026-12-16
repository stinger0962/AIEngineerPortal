"""Workflow integration tests are static and mocked; never contact production."""
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
from urllib.error import HTTPError, URLError
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location('renderer', ROOT / 'scripts/render-release-helper.py')
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)
SHA = 'a' * 40


class ReleaseWorkflowIntegrationTests(unittest.TestCase):
    def test_rendered_helper_passes_bash_syntax_without_execution(self):
        source = (ROOT / 'scripts/release-image-state.py').read_text()
        for action in ('prepare', 'prepare-auto', 'rollback'):
            output = MODULE.render(action, SHA, source, 'b' * 64 if action != 'rollback' else None)
            self.assertIn(source.rstrip(), output)
            self.assertIn('python3 -B - ' + action + ' ' + SHA, output)
            if action.startswith('prepare'):
                self.assertLess(output.index('Not enough RAM headroom'), output.index('python3 -B - '))
                self.assertIn('test "$disk_kib" -ge 6000000', output)
                self.assertIn('test "$free_kib" -ge 1850000', output)
            else:
                self.assertNotIn('/proc/meminfo', output)
            result = subprocess.run(['bash', '-n'], input=output, text=True, capture_output=True)
            self.assertEqual(result.returncode, 0)

    def test_low_disk_diagnostics_exit_without_running_release_capture(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            def stub(name, body):
                file = root / name
                file.write_text("#!/usr/bin/env bash\n" + body + "\n")
                file.chmod(0o700)
            stub('awk', 'if [[ "$*" == *MemAvailable* ]]; then printf "2000000\\n"; else exec /usr/bin/awk "$@"; fi')
            stub('df', 'printf "Filesystem 1024-blocks Used Available Capacity Mounted\\nroot 40000000 35000000 5000000 90%% /\\n"')
            stub('docker', 'test "$*" = "system df" || exit 3; printf "Images 8 4 8GB 3GB\\nLocal Volumes 2 2 2GB 0B\\nsecret-sentinel\\n"')
            env = {**os.environ, 'PATH': tmp + ':' + os.environ['PATH']}
            output = MODULE.render('prepare-auto', SHA, "raise RuntimeError('should not execute')", 'b' * 64)
            p = subprocess.run(['bash'], input=output, env=env, text=True, capture_output=True)
            self.assertEqual(p.returncode, 1, p.stderr)
            self.assertIn('5000000 KiB available, 6000000 required', p.stdout)
            self.assertIn('Images 8 4 8GB 3GB', p.stdout)
            self.assertNotIn('secret-sentinel', p.stdout + p.stderr)
            self.assertNotIn('should not execute', p.stdout + p.stderr)
            self.assertNotIn('capacity checks passed', p.stdout)

    def test_authorized_audit_only_never_contains_capture_even_with_plenty_of_space(self):
        script = MODULE.render('prepare-auto', SHA, "raise RuntimeError('CAPTURE_FORBIDDEN')",
                               'b' * 64, "print('MOCK_READ_ONLY')", audit_only=True)
        self.assertNotIn('CAPTURE_FORBIDDEN',script)
        self.assertNotIn('prepare-auto',script)
        for free in (4_040_188, 10_001_000):
            with tempfile.TemporaryDirectory() as tmp:
                df = Path(tmp)/'df'
                df.write_text("#!/bin/sh\n" +
                    f'printf "Filesystem blocks Used Available Capacity Mounted\\nroot 48000000 34000000 {free} 80%% /\\n"\n')
                df.chmod(0o700)
                env={**os.environ, 'PATH':tmp+':'+os.environ['PATH']}
                result=subprocess.run(['bash'], input=script, text=True, env=env, capture_output=True)
                self.assertEqual(result.returncode,78,result.stderr)
                self.assertIn('MOCK_READ_ONLY',result.stdout)
                self.assertIn(str(free),result.stdout)
                self.assertIn('deployment intentionally stopped',result.stdout)
                self.assertNotIn('capacity checks passed',result.stdout)
        self.assertFalse(MODULE.FORWARD_AUDIT_ONLY)

    def test_arbitrary_action_sha_and_delimiter_are_rejected(self):
        for action, sha, source in [('pull', SHA, ''), ('rollback', '$(command)', ''),
                                    ('prepare', SHA + '\n', ''),
                                    ('prepare', SHA, MODULE.DELIMITER)]:
            with self.assertRaises(ValueError):
                MODULE.render(action, sha, source)

    def test_rollback_requires_main_before_rendering(self):
        with patch.dict(os.environ, {'RELEASE_ACTION': 'rollback', 'RELEASE_SHA': SHA,
                                    'GITHUB_REF': 'refs/heads/feature'}, clear=True), \
             contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(MODULE.main(), 1)
        self.assertEqual(output.getvalue(), '')

    def test_forward_capacity_precedes_mutation_without_rollback_state(self):
        text = (ROOT / '.github/workflows/deploy.yml').read_text()
        deploy = text.split('  deploy:\n', 1)[1]
        self.assertLess(deploy.index('Check release capacity before pulling'),
                        deploy.index('Deploy on droplet'))
        self.assertIn('RELEASE_ACTION: capacity-only', deploy)
        self.assertIn('RELEASE_SHA: ${{ github.sha }}', deploy)
        self.assertNotIn('backup-db.sh', deploy)
        shadow = deploy.index('Run the candidate in a capped, network-isolated container')
        self.assertLess(shadow, deploy.index('upsert_env()'))
        self.assertLess(shadow, deploy.index('git reset --hard'))
        self.assertIn('--memory=1536m --memory-swap=1536m', deploy)
        self.assertIn('mem_limit: 1536m', deploy)
        self.assertIn('memswap_limit: 1536m', deploy)
        self.assertNotIn('production-preflight.sh', deploy)
        output = MODULE.render('capacity-only', SHA, "raise RuntimeError('NO_CAPTURE')")
        self.assertNotIn('NO_CAPTURE', output)
        self.assertNotIn('prepare-auto', output)
        self.assertIn('test "$disk_kib" -ge 6000000', output)
        self.assertIn('test "$free_kib" -ge 1850000', output)
        self.assertEqual(subprocess.run(['bash', '-n'], input=output, text=True).returncode, 0)

    def test_transient_registry_failure_retries_only_the_exact_image_before_mutation(self):
        workflow = (ROOT / '.github/workflows/deploy.yml').read_text()
        deploy = workflow.split('      - name: Deploy on droplet', 1)[1].split('      - name: Verify health via SSH', 1)[0]
        pulls = deploy.index('pull_release_image "$image"')
        self.assertLess(pulls, deploy.index('docker run -d --network none'))
        self.assertLess(deploy.index('pull_release_image ghcr.io/'), deploy.index('upsert_env()'))
        self.assertLess(deploy.index('pull_release_image ghcr.io/'), deploy.index('git reset --hard'))
        body = deploy.split('            pull_release_image() {', 1)[1].split('\n            }', 1)[0]
        body = 'pull_release_image() {' + body + '\n}\n'
        image = 'ghcr.io/example/portal/frontend:' + SHA
        for scenario, expected, count, delays in [
            ('immediate', 0, 1, []),
            ('recover', 0, 2, ['sleep 3']),
            ('offline', 37, 3, ['sleep 3','sleep 6']),
            ('auth', 37, 1, []),
            ('missing', 37, 1, []),
            ('disk', 37, 1, []),
            ('layer-digest', 37, 1, []),
            ('bad-gateway', 0, 2, ['sleep 3']),
        ]:
            with self.subTest(scenario=scenario), tempfile.TemporaryDirectory() as temp:
                calls = Path(temp) / 'calls'
                stubs = r"""
docker() {
  printf '%s\n' "$*" >> "$CALLS"
  local count
  count=$(grep -c '^pull ' "$CALLS")
  case "$SCENARIO" in
    immediate) return 0 ;;
    recover) if [ "$count" -gt 1 ]; then return 0; fi ;;
    auth) echo 'unauthorized: service unavailable'; return 37 ;;
    missing) echo 'manifest unknown'; return 37 ;;
    disk) echo 'no space left on device'; return 37 ;;
    layer-digest) echo 'layer a502e: digest mismatch'; return 37 ;;
    bad-gateway) if [ "$count" -gt 1 ]; then return 0; fi; echo 'HTTP 502 Bad Gateway'; return 37 ;;
  esac
  echo 'Error response from daemon: error from registry: unavailable' >&2
  return 37
}
sleep() { echo "sleep $*" >> "$CALLS"; }
"""
                res = subprocess.run(['sh'], input='set -e\n' + stubs + body + '\npull_release_image "$IMAGE"\n',
                                     env={**os.environ, 'CALLS': str(calls), 'SCENARIO': scenario, 'IMAGE': image},
                                     text=True, capture_output=True)
                self.assertEqual(res.returncode, expected, res.stderr)
                seen = calls.read_text().splitlines()
                self.assertEqual([x for x in seen if x.startswith('pull ')], ['pull ' + image] * count)
                self.assertEqual([x for x in seen if x.startswith('sleep ')], delays)

    def test_retention_waits_for_all_release_checks_and_is_the_last_step(self):
        text = (ROOT / '.github/workflows/deploy.yml').read_text()
        deploy = text.split('  deploy:\n', 1)[1]
        self.assertLess(deploy.index('Verify health via SSH'), deploy.index('Verify public HTTPS endpoints'))
        self.assertLess(deploy.index('Verify public HTTPS endpoints'), deploy.index('Verify the live Yang answer route'))
        self.assertLess(deploy.index('Verify the live Yang answer route'), deploy.index('Retire superseded Portal images'))
        cleanup = deploy.split('Retire superseded Portal images', 1)[1]
        self.assertNotIn('if:', cleanup)
        self.assertIn('python3 -B scripts/retire-portal-release-images.py "${{ github.sha }}"', cleanup)
        self.assertNotIn('  rollback:\n', text)
        self.assertNotIn('rollback_release_sha', text)
        self.assertNotIn('git clean', deploy)
        self.assertNotIn('continue-on-error', text)
        self.assertIn('cc.leipan.portal.retention=ephemeral-v1', text)
        self.assertIn('cc.leipan.portal.component=${{ matrix.service }}', text)
        self.assertIn('org.opencontainers.image.revision=${{ github.sha }}', text)
        self.assertIn('cache-from: type=gha,scope=portal-${{ matrix.service }}', text)



class RollbackSourceGuardTests(unittest.TestCase):
    def setUp(self):
        spec = importlib.util.spec_from_file_location('source_guard', ROOT / 'scripts/require-current-rollback-source.py')
        self.guard = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.guard)

    def run_guard(self, actual=SHA, error=None, **changes):
        env = {'GITHUB_REF': 'refs/heads/main', 'GITHUB_SHA': SHA,
               'GITHUB_REPOSITORY': 'stinger0962/AIEngineerPortal', 'GH_TOKEN': 'secret-sentinel'}
        env.update(changes)
        output = io.StringIO()
        with patch.dict(os.environ, env, clear=True), \
             patch.object(self.guard, 'fetch_main_sha', return_value=actual, side_effect=error) as fetch, \
             contextlib.redirect_stdout(output):
            code = self.guard.main()
        self.assertNotIn('secret-sentinel', output.getvalue())
        return code, fetch

    def test_current_main_passes_without_forward_ci_requirement(self):
        self.assertEqual(self.run_guard()[0], 0)

    def test_old_main_rerun_and_api_failure_fail_closed(self):
        self.assertEqual(self.run_guard(actual='b' * 40)[0], 1)
        self.assertEqual(self.run_guard(error=RuntimeError('secret-sentinel'))[0], 1)

    def test_wrong_ref_or_context_stops_before_api(self):
        for change in ({'GITHUB_REF': 'refs/heads/old'}, {'GH_TOKEN': ''},
                       {'GITHUB_REPOSITORY': 'other/repo'}, {'GITHUB_SHA': 'bad'}):
            code, fetch = self.run_guard(**change)
            self.assertEqual(code, 1)
            fetch.assert_not_called()



spec=importlib.util.spec_from_file_location('audit',ROOT/'scripts/release-disk-audit.py')
audit=importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)
frontend='ghcr.io/stinger0962/aiengineerportal/frontend'
backend='ghcr.io/stinger0962/aiengineerportal/backend'
ids={ch:'sha256:'+ch*64 for ch in 'abcdef'}
tag=lambda ch:ch*40


class ReleaseDiskAuditTests(unittest.TestCase):
    def test_excludes_every_running_or_rollback_image_alias_and_pending_candidate(self):
        inventory={
            ids['a']:{(frontend,tag('1'))},
            ids['b']:{(backend,tag('2'))},
            ids['c']:{(frontend,tag('3'))},
            ids['d']:{(backend,tag('4')),('local-copy','latest')},
            ids['e']:{(frontend,tag('5'))},
            ids['f']:{(frontend,'latest')},
        }
        unique={(r,t,i[7:19]):10_000 for i,aliases in inventory.items() for r,t in aliases}
        chosen=audit.propose(inventory,{ids['a'],ids['b']},unique,tag('3'))
        self.assertEqual(chosen,[{'component':'frontend','release':tag('5'),'image':ids['e'],
                                  'approx_unique_bytes':10_000}])

    def test_duplicate_short_image_id_never_suggested(self):
        twin='sha256:'+'e'*12+'d'*52
        row={ids['e']:{(frontend,tag('5'))},twin:{(frontend,tag('6'))}}
        self.assertEqual(audit.propose(row,set(),{(frontend,tag('5'),'e'*12):900},tag('c')),[])

    def test_only_exact_release_rows_with_no_containers_enter_size_map(self):
        table='\n'.join([
           'Images space usage:',
           'REPOSITORY  TAG  IMAGE ID  CREATED  SIZE  SHARED SIZE  UNIQUE SIZE  CONTAINERS',
           f'{frontend}  {tag("1")}  {"e"*12}  3 days ago  1.9GB  1.5GB  400MB  0',
           f'{backend}  {tag("2")}  {"a"*12}  1 day ago  400MB  0B  400MB  1',
           f'other.repo  {tag("6")}  {"b"*12}  2 days ago  5GB  0B  5GB  0',
           'Containers space usage:',
           f'{frontend}  {tag("3")}  {"f"*12}  3 days ago  2GB  0B  2GB  0',
        ])
        self.assertEqual(audit.unique_report(table),{(frontend,tag('1'),'e'*12):400_000_000})

    def test_never_ignores_bad_rollback_record_or_follows_symlink(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp)/'state'
            d.mkdir(mode=0o700)
            r=d/(tag('1')+'.json')
            data={'version':1,'candidate_sha':tag('1'),'previous_sha':tag('2'),'compose_sha256':'a'*64,
                  'images':{'frontend':ids['a'],'backend':ids['b']}}
            r.write_text(json.dumps(data))
            r.chmod(0o600)
            self.assertEqual(audit.rollback_images(d),({ids['a'],ids['b']},1))
            bad=d/(tag('3')+'.json')
            bad.symlink_to(r)
            with self.assertRaises(OSError):
                audit.rollback_images(d)

    def test_invalid_inventory_fails_closed(self):
        with self.assertRaises(ValueError):
            audit.tag_map(f'{frontend}\t{tag("1")}\twrong-id')


class ManagedRetirementTests(unittest.TestCase):
    def setUp(self):
        spec = importlib.util.spec_from_file_location(
            'retirement', ROOT / 'scripts/retire-portal-release-images.py')
        self.retention = r = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(r)
        self.live_ids = {'sha256:' + '8' * 64, 'sha256:' + '9' * 64}
        self.old = 'b' * 40
        self.candidate = 'sha256:' + '1' * 64
        self.legacy = 'sha256:' + '2' * 64
        self.outsider = 'sha256:' + '3' * 64
        self.aliased = 'sha256:' + '4' * 64
        self.attached = 'sha256:' + '5' * 64
        self.current = 'sha256:' + '6' * 64
        self.ref = r.PREFIX+'frontend:'+self.old
        self.fixture = {
            self.ref: (self.candidate, [self.ref], self.labels('frontend', self.old)),
            r.PREFIX+'backend:'+self.old: (self.legacy, [r.PREFIX+'backend:'+self.old], {}),
            r.PREFIX+'backend:'+'c'*40: (self.aliased, [r.PREFIX+'backend:'+'c'*40,'other/alias:latest'],
                                        self.labels('backend', 'c'*40)),
        }
        self.rows = '\n'.join([
            r.PREFIX+'frontend\t'+self.old+'\t'+self.candidate,
            r.PREFIX+'backend\t'+self.old+'\t'+self.legacy,
            'another/project\t'+self.old+'\t'+self.outsider,
            r.PREFIX+'backend\t'+'c'*40+'\t'+self.aliased,
            'other/alias\t'+self.old+'\t'+self.aliased,
            r.PREFIX+'frontend\t'+'d'*40+'\t'+self.attached,
            r.PREFIX+'frontend\t'+SHA+'\t'+self.current,
        ])

    def labels(self, service, sha):
        r = self.retention
        return {r.MARKER: r.POLICY, r.REVISION: sha, r.COMPONENT: service}

    def dry_run(self, *, health=None, later_attached=None, inspect=None, checkout=SHA):
        r = self.retention
        protected = self.live_ids | {self.attached}
        commands = []
        def docker(args, **opts):
            commands.append((args, opts))
            if args[:2] == ['image','ls']:
                return self.rows
            if args == ['image','rm','--no-prune',self.ref]:
                return ''
            raise AssertionError('unexpected Docker operation')
        output = io.StringIO()
        with patch.object(r.AUDIT, 'command', side_effect=docker), \
             patch.object(r.STATE, 'command', return_value=checkout), \
             patch.object(r, 'existing_lock', return_value=contextlib.nullcontext()), \
             patch.object(r, 'healthy_release', side_effect=health or (lambda _: self.live_ids)), \
             patch.object(r.AUDIT, 'container_images',
                          side_effect=[protected, later_attached or protected]), \
             patch.object(r, 'inspect_image', side_effect=inspect or self.fixture.__getitem__), \
             patch.object(r.time, 'sleep'), \
             patch.object(r.shutil,'disk_usage', return_value=SimpleNamespace(free=8192*1024)), \
             patch.object(r.sys, 'argv', ['retire', SHA]), contextlib.redirect_stdout(output):
            code = r.main()
        return code, commands, output.getvalue()

    def test_real_docker_wrapper_accepts_the_bounded_retirement_timeout(self):
        r = self.retention
        args = ['image','rm','--no-prune',self.ref]
        response = SimpleNamespace(stdout='fixture docker output\n')
        with patch.object(r.AUDIT.subprocess,'run',return_value=response) as subprocess_run:
            self.assertEqual(r.AUDIT.command(args,timeout=25),'fixture docker output')
            call = subprocess_run.call_args
            self.assertEqual(call.args[0],r.AUDIT.DOCKER+args)
            self.assertEqual(call.kwargs['timeout'],25)
            self.assertTrue(call.kwargs['check'])
            with self.assertRaises(ValueError):
                r.AUDIT.command(args,timeout=26)
            self.assertEqual(subprocess_run.call_count,1)

    def test_only_matching_unreferenced_owned_image_is_removed_without_force(self):
        code, ops, out = self.dry_run()
        self.assertEqual(code, 0)
        self.assertEqual([args for args, _ in ops if args[:2] == ['image','rm']],
                         [['image','rm','--no-prune',self.ref]])
        self.assertIn('1 superseded', out)

    def test_unreadable_candidate_does_not_block_proven_candidate_or_allow_aliases(self):
        r = self.retention
        unreadable = r.PREFIX+'backend:'+self.old
        def inspect(ref):
            if ref == unreadable:
                raise OSError('private engine error body')
            return self.fixture[ref]
        code, ops, out = self.dry_run(inspect=inspect)
        self.assertEqual(code,1)
        self.assertIn('1 candidate(s) deferred',out)
        self.assertIn('protected backend:',out)
        self.assertNotIn('private engine error body',out)
        self.assertEqual([a for a, _ in ops if a[:2] == ['image','rm']],
                         [['image','rm','--no-prune',self.ref]])


    def test_exact_legacy_index_only_fallback_keeps_other_tags_and_attached_images_safe(self):
        r = self.retention
        repo = r.PREFIX+'backend'
        rev = r.PRE_POLICY_RELEASE
        ref = repo+':'+rev
        index = r.PRE_POLICY_DIGESTS['backend']
        rows = [repo+'\t'+rev+'\t'+index]
        ops = []
        active = set(self.live_ids)
        def docker(args, **opts):
            ops.append(args)
            if args[:2] == ['image','ls']:
                return '\n'.join(rows)
            if args == ['image','rm','--no-prune',ref]:
                return ''
            raise AssertionError(args)
        def no_platform_details(_):
            raise OSError('secret engine message')
        def run():
            with patch.object(r.AUDIT,'command',side_effect=docker), \
                 patch.object(r.STATE,'command',return_value=SHA), \
                 patch.object(r,'existing_lock',side_effect=contextlib.nullcontext), \
                 patch.object(r,'healthy_release',return_value=self.live_ids), \
                 patch.object(r.AUDIT,'container_images',return_value=active), \
                 patch.object(r,'inspect_image',side_effect=no_platform_details), \
                 patch.object(r.shutil,'disk_usage',return_value=SimpleNamespace(free=8192*1024)), \
                 patch.object(r.sys,'argv',['retire',SHA]), contextlib.redirect_stdout(io.StringIO()) as output:
                code = r.main()
            self.assertNotIn('secret engine message',output.getvalue())
            return code,output.getvalue()

        active.add(index)
        self.assertEqual(run()[0],0)
        self.assertFalse(any(a[:2]==['image','rm'] for a in ops))
        active.remove(index)
        rows.append('other/project\tlatest\t'+index)
        self.assertEqual(run()[0],1)
        self.assertFalse(any(a[:2]==['image','rm'] for a in ops))
        rows.pop()
        rows[0] = repo+'\t'+rev+'\t'+'sha256:'+'9'*63+'8'
        self.assertEqual(run()[0],1)
        self.assertFalse(any(a[:2]==['image','rm'] for a in ops))
        rows[0] = repo+'\t'+rev+'\t'+index
        code, output = run()
        self.assertEqual(code,0)
        self.assertIn('verified legacy backend',output)
        self.assertEqual([a for a in ops if a[:2]==['image','rm']], [['image','rm','--no-prune',ref]])


    def test_no_mutation_if_unhealthy_or_stale_checkout(self):
        for options in ({'health': lambda _: None}, {'checkout': self.old}):
            with self.subTest(options=options):
                code, ops, _ = self.dry_run(**options)
                self.assertEqual(code, 1)
                self.assertEqual(ops, [])

    def test_racing_image_reference_or_live_switch_fails_closed(self):
        for options in ({'later_attached': self.live_ids | {self.candidate}},
                        {'health': [self.live_ids, {'sha256:'+'7'*64}]}):
            with self.subTest(options=options):
                code, ops, out = self.dry_run(**options)
                self.assertEqual(code, 1)
                self.assertTrue(all(args[:2] != ['image','rm'] for args, _ in ops))
                self.assertNotIn(self.ref, out)


    def test_one_pre_policy_tag_requires_exact_repository_digest(self):
        r = self.retention
        ref = r.PREFIX+'frontend:'+r.PRE_POLICY_RELEASE
        expected = r.PREFIX+'frontend@'+r.PRE_POLICY_DIGESTS['frontend']
        with patch.object(r.AUDIT,'command',return_value=json.dumps([expected])) as command:
            self.assertTrue(r.retireable(ref, {}, 'frontend', r.PRE_POLICY_RELEASE))
            self.assertFalse(r.retireable(ref, {}, 'frontend', '1'*40))
            self.assertFalse(r.retireable(ref.replace('frontend','backend'), {}, 'frontend', r.PRE_POLICY_RELEASE))
            self.assertFalse(r.retireable(ref, {r.MARKER:'other-policy'}, 'frontend', r.PRE_POLICY_RELEASE))
            command.assert_called_once_with(['image','inspect','--format','{{json .RepoDigests}}',ref])
        wrong = r.PREFIX+'frontend@sha256:'+'a'*64
        with patch.object(r.AUDIT,'command',return_value=json.dumps([wrong])):
            self.assertFalse(r.retireable(ref, {}, 'frontend', r.PRE_POLICY_RELEASE))

    def test_failed_shadow_and_interrupted_retirement_reconcile_on_a_later_healthy_release(self):
        r = self.retention
        releases = ['a'*40, 'b'*40, 'c'*40, 'd'*40]
        inventory = {}
        live = {}
        removed = []
        checkout = None
        abort_after = None

        def pull(sha, services=('backend','frontend')):
            for component in services:
                ref = r.PREFIX+component+':'+sha
                prefix = str(releases.index(sha)*2 + ('backend','frontend').index(component) + 1)
                inventory[ref] = ('sha256:'+prefix*64, [ref], self.labels(component,sha))

        def switch(sha):
            nonlocal checkout
            checkout = sha
            live.clear()
            for component in ('backend','frontend'):
                active_ref = r.PREFIX+component+':'+sha
                image, _, data = inventory[active_ref]
                inventory[active_ref] = (image, [active_ref, 'infra-'+component+':latest'], data)
                live[component] = image
                for ref,(other, aliases, labels) in list(inventory.items()):
                    old_alias = 'infra-'+component+':latest'
                    if ref != active_ref and old_alias in aliases:
                        inventory[ref] = (other, [a for a in aliases if a != old_alias], labels)

        def docker(args, **opts):
            if args[:2] == ['image','ls']:
                return '\n'.join(a.rsplit(':',1)[0]+'\t'+a.rsplit(':',1)[1]+'\t'+image
                                 for _, (image, aliases, _) in inventory.items() for a in aliases)
            if args[:2] == ['image','inspect']:
                return ' '.join(json.dumps(item) for item in inventory[args[-1]])
            if args[:2] == ['container','inspect']:
                name = args[-1].split('-')[1]
                return ' '.join(json.dumps(item) for item in (
                    live[name], 'running', 'healthy', {'com.docker.compose.project':'infra',
                                                       'com.docker.compose.service':name}))
            if args[:3] == ['image','rm','--no-prune']:
                ref = args[3]
                if abort_after is not None and len(removed) >= abort_after:
                    raise OSError('simulated raw error must not be printed')
                self.assertNotIn(inventory[ref][0], live.values())
                self.assertEqual(inventory[ref][1], [ref])
                removed.append(ref)
                del inventory[ref]
                return ''
            raise AssertionError(args[:3])

        def invoke(sha):
            out = io.StringIO()
            with patch.object(r.sys, 'argv', ['retire', sha]), contextlib.redirect_stdout(out):
                code = r.main()
            self.assertNotIn('simulated raw error', out.getvalue())
            return code, out.getvalue()

        with patch.object(r.AUDIT,'command',side_effect=docker), \
             patch.object(r.STATE,'command',side_effect=lambda _: checkout), \
             patch.object(r,'existing_lock',side_effect=contextlib.nullcontext), \
             patch.object(r.AUDIT,'container_images',side_effect=lambda: set(live.values())), \
             patch.object(r.shutil,'disk_usage',return_value=SimpleNamespace(free=8192*1024)):
            a,b,c,d = releases
            pull(a)
            switch(a)
            pull(b, ('frontend',))  # Shadow container was removed; the unsuccessful image remains.
            self.assertEqual(invoke(b)[0],1)
            self.assertEqual(len(inventory),3)
            self.assertFalse(removed)
            pull(c)
            switch(c)
            abort_after = 1
            self.assertEqual(invoke(c)[0],1)
            self.assertEqual(len(removed),1)
            self.assertTrue(all(any(ref.endswith(':'+c) and row[0]==image
                                    for ref,row in inventory.items()) for image in live.values()))
            pull(d)
            switch(d)
            abort_after = None
            code, log = invoke(d)
            self.assertEqual(code,0)
            self.assertIn('4 superseded managed references retired',log)
            self.assertEqual(len(removed),5)
            self.assertTrue(any(ref.endswith(':'+b) for ref in removed))
            self.assertEqual(set(inventory),{r.PREFIX+c+':'+d for c in ('backend','frontend')})


    def test_labels_with_spaces_are_parsed_without_splitting_json(self):
        self.assertEqual(self.retention.fields('"id" ["repo"] {"label":"two words"}'),
                         ['id',['repo'],{'label':'two words'}])

    def test_fresh_host_lock_does_not_create_state_files(self):
        r = self.retention
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch.object(r.STATE,'APP',root), patch.object(r.STATE,'STATE',root/'not-created'):
                with r.existing_lock():
                    self.assertEqual(list(root.iterdir()), [])
                self.assertEqual(list(root.iterdir()), [])



@unittest.skipUnless(
    os.environ.get('GITHUB_ACTIONS') == 'true'
    and os.environ.get('RUNNER_ENVIRONMENT') == 'github-hosted'
    and os.environ.get('GITHUB_EVENT_NAME') == 'pull_request'
    and os.environ.get('GITHUB_HEAD_REF') == 'nanase/portal-image-recovery-rehearsal'
    and sys.version_info[:2] == (3, 11),
    'one isolated GitHub-hosted recovery rehearsal, never on main or a production host',
)
class PortalImageRecoveryRehearsal(unittest.TestCase):
    def test_registry_and_full_pull_without_running_image(self):
        spec = importlib.util.spec_from_file_location('disk_audit', ROOT / 'scripts/release-disk-audit.py')
        audit = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(audit)

        try:
            config = audit.registry_config(audit.ONLY_RELEASE)
            exact = config == audit.ONLY_IMAGE
            print('RECOVERY metadata status: ' + ('exact match' if exact else f'different config digest: {config}'))
        except HTTPError as exc:
            exact = False
            print(f'RECOVERY metadata status: HTTP {exc.code}')
        except URLError as exc:
            exact = False
            print(f'RECOVERY metadata status: {type(exc.reason).__name__}')
        except Exception as exc:
            exact = False
            print(f'RECOVERY metadata status: {type(exc).__name__}')

        # Fixed local runner daemon and empty credentials. No container starts,
        # tagging, push, delete, registry writes, or contact with the Droplet.
        ref = f'{audit.ONLY_REPO}:{audit.ONLY_RELEASE}'
        with tempfile.TemporaryDirectory() as docker_config:
            cli = ['docker', '--config', docker_config, '--host', 'unix:///var/run/docker.sock']
            env = {'PATH': os.environ['PATH'], 'LANG': 'C.UTF-8'}
            operations = [
                ('pull', ['image', 'pull', '--platform', 'linux/amd64', ref], 220),
                ('inspect', ['image', 'inspect', '--format', '{{json .Id}} {{json .RepoDigests}}', ref], 12),
            ]
            for stage, args, timeout in operations:
                try:
                    proc = subprocess.run(cli + args, capture_output=True, text=True, env=env, timeout=timeout)
                except subprocess.TimeoutExpired:
                    self.fail(f'RECOVERY disposable pull: {stage} timed out')
                if proc.returncode != 0:
                    msg = (proc.stderr + '\n' + proc.stdout).lower()
                    categories = ['manifest unknown', 'unauthorized', 'denied', 'timeout', 'no space left', 'i/o timeout', 'connection refused']
                    category = next((label for label in categories if label in msg), 'unclassified')
                    self.fail(f'RECOVERY disposable pull: {stage} failed ({category})')
            actual, repo_digests = proc.stdout.split(' ', 1)
            self.assertEqual(json.loads(actual), audit.ONLY_IMAGE, 'RECOVERY image identity mismatch')
            digests = json.loads(repo_digests)
            self.assertTrue(digests and all(d.startswith(audit.ONLY_REPO + '@sha256:') and audit.IMAGE.fullmatch(d.split('@')[1]) for d in digests))
            print('RECOVERY verified Docker RepoDigests: ' + ','.join(digests))
            native = subprocess.run(cli + ['manifest', 'inspect', '--verbose', ref], capture_output=True,
                                    text=True, env=env, timeout=35)
            # No credentials, response body, layer names or raw errors enter logs.
            if native.returncode == 0:
                rows = json.loads(native.stdout)
                rows = rows if type(rows) is list else [rows]
                for row in rows:
                    descriptor = row.get('Descriptor', {})
                    platform = descriptor.get('platform', {})
                    manifest = row.get('OCIManifest', row.get('SchemaV2Manifest', {})) or {}
                    config = manifest.get('config', {}).get('digest', '')
                    digest = descriptor.get('digest', '')
                    if audit.IMAGE.fullmatch(digest) and audit.IMAGE.fullmatch(config):
                        print('RECOVERY native manifest: ' + str(platform.get('architecture') in ('amd64','arm64'))
                              + ' ' + digest + ' ' + config)
            else:
                print('RECOVERY native no-download manifest unavailable')
        print('RECOVERY disposable pull: all layers retrieved; exact local image ID confirmed')
        # The old helper is diagnostic; the actual isolated pull must match.


if __name__ == '__main__':
    unittest.main()
