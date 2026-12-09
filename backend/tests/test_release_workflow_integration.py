"""Workflow integration tests are static and mocked; never contact production."""
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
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
        self.assertTrue(MODULE.FORWARD_AUDIT_ONLY)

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

    def test_forward_capture_precedes_mutation_and_does_not_overwrite_state(self):
        text = (ROOT / '.github/workflows/deploy.yml').read_text()
        deploy = text.split('  deploy:\n', 1)[1].split('  rollback:\n', 1)[0]
        self.assertLess(deploy.index('Capture previous application images'),
                        deploy.index('Deploy on droplet'))
        self.assertIn("RELEASE_ACTION: ${{ github.event_name == 'push' && 'prepare-auto' || 'prepare' }}", deploy)
        self.assertIn('RELEASE_SHA: ${{ github.sha }}', deploy)
        self.assertNotIn('backup-db.sh', deploy)
        shadow = deploy.index('Run the candidate in a capped, network-isolated container')
        self.assertLess(shadow, deploy.index('upsert_env()'))
        self.assertLess(shadow, deploy.index('git reset --hard'))
        self.assertIn('--memory=1536m --memory-swap=1536m', deploy)
        self.assertIn('mem_limit: 1536m', deploy)
        self.assertIn('memswap_limit: 1536m', deploy)
        self.assertNotIn('production-preflight.sh', deploy)

    def test_rollback_uses_current_main_trust_and_no_forward_mutations(self):
        text = (ROOT / '.github/workflows/deploy.yml').read_text()
        rollback = text.split('  rollback:\n', 1)[1]
        self.assertIn("github.event_name == 'workflow_dispatch' && inputs.operation == 'rollback'", rollback)
        self.assertIn('test "$GITHUB_REF" = refs/heads/main', rollback)
        self.assertIn('RELEASE_ACTION: rollback', rollback)
        self.assertIn('run: python3 -B scripts/require-current-rollback-source.py', rollback)
        self.assertLess(rollback.index('Verify rollback workflow is still current main'),
                        rollback.index('Restore recorded previous application images'))
        self.assertIn('RELEASE_SHA: ${{ inputs.rollback_release_sha }}', rollback)
        self.assertIn('fingerprint: SHA256:5l+l4ylrZutSMsq0T8rtMv5jF6cDPm6XtcnbwWWNSX4', rollback)
        self.assertIn('run: python3 -B scripts/public-smoke.py', rollback)
        for forbidden in ('require-release-ci.py', 'docker/build-push-action',
                          'upsert_env', 'docker login', 'git checkout', 'pg_restore'):
            self.assertNotIn(forbidden, rollback)
        trigger = text.split('concurrency:', 1)[0]
        self.assertIn('branches: [main]', trigger)
        self.assertNotIn('tags:', trigger)
        self.assertNotIn('workflow_run:', trigger)
        self.assertIn('group: production-release', text)
        self.assertIn('cancel-in-progress: false', text)
        self.assertNotIn('continue-on-error', text)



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


class SingleImageReclaimTests(unittest.TestCase):
    def run_reclaim(self, *, free=4_040_088, manifest=None, protected=False):
        seen = []
        target = audit.ONLY_REPO + ':' + audit.ONLY_RELEASE
        with tempfile.TemporaryDirectory() as tmp:
            def fake(args, timeout=12):
                seen.append(tuple(args))
                if args[0]=='info':return tmp
                if args[:2]==['image','ls']:return audit.ONLY_REPO+'\t'+audit.ONLY_RELEASE+'\t'+audit.ONLY_IMAGE
                if args==['system','df','-v']:
                    return ('Images space usage:\n'
                            + audit.ONLY_REPO+'  '+audit.ONLY_RELEASE+'  '+audit.ONLY_IMAGE[7:19]
                            +'  2 days ago  4GB  0B  4GB  0')
                if args==['image','inspect','--format','{{.Id}}',target]:return audit.ONLY_IMAGE
                if args==['image','rm',target]:return 'Untagged'
                raise AssertionError(args)
            with contextlib.ExitStack() as st:
                for obj,name,val in [
                    (audit,'APP',Path(tmp)),(audit,'command',fake),
                    (audit,'registry_config',lambda _:manifest),
                    (audit,'existing_deployment_lock',contextlib.nullcontext),
                    (audit,'rollback_images',lambda:({audit.ONLY_IMAGE} if protected else set(),10)),
                    (audit,'container_images',lambda:{'sha256:'+'a'*64}),
                    (audit.shutil,'disk_usage',lambda _:SimpleNamespace(free=free*1024)),
                ]:st.enter_context(patch.object(obj,name,val))
                stdout=st.enter_context(contextlib.redirect_stdout(io.StringIO()))
                audit.reclaim_one(SHA)
        return seen,stdout.getvalue()

    def test_reclaim_only_the_pinned_local_tag_with_registry_and_safety_proof(self):
        seen,out=self.run_reclaim(manifest=audit.ONLY_IMAGE)
        self.assertEqual([x for x in seen if x[:2]==('image','rm')],[
            ('image','rm',audit.ONLY_REPO+':'+audit.ONLY_RELEASE)])
        self.assertIn('removed one approved local frontend tag',out)

    def test_no_reclaim_if_mismatch_protected_or_no_longer_needed(self):
        for fields in ({'manifest':None},{'manifest':audit.ONLY_IMAGE,'protected':True},
                       {'manifest':audit.ONLY_IMAGE,'free':6_000_010}):
            seen,out=self.run_reclaim(**fields)
            self.assertNotIn(('image','rm'),tuple(x[:2] for x in seen))
            self.assertTrue('stopped before deletion' in out or 'no deletion performed' in out)

    def test_reclaim_renderer_excludes_production_capture_and_stops(self):
        script=MODULE.render('prepare-auto',SHA,"raise RuntimeError('CAPTURE_FORBIDDEN')",
                             'b'*64,"print('APPROVED_RECLAIM_MOCK')",audit_only=True,reclaim_only=True)
        self.assertIn('--reclaim-approved-one',script)
        self.assertNotIn('CAPTURE_FORBIDDEN',script)
        self.assertIn('exit 78',script)
        with self.assertRaises(ValueError):
            MODULE.render('prepare-auto',SHA,'source','b'*64,'audit',reclaim_only=True)



class HistoricalImageCleanupTests(unittest.TestCase):
    def load_audit(self):
        spec = importlib.util.spec_from_file_location('audit', ROOT/'scripts/release-disk-audit.py')
        audit = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(audit)
        return audit

    def test_history_targets_only_unattached_single_alias_portal_sha_images(self):
        audit = self.load_audit()
        frontend = audit.ONLY_REPO
        backend = frontend.rsplit('/',1)[0] + '/backend'
        active, stale, foreign, aliased, current, latest, previous = [
            'sha256:' + c * 64 for c in 'abcdef1']
        tags = {active:{(frontend,'a'*40)}, stale:{(frontend,'b'*40)},
                foreign:{('ghcr.io/another/project','c'*40)},
                aliased:{(frontend,'d'*40),('danger-to-other-project','same-id')},
                current:{(frontend,'e'*40)}, latest:{(backend,'latest')},
                previous:{(backend,'f'*40)}}
        unique = {(frontend,'b'*40,'b'*12):4018000000}
        self.assertEqual(audit.historical_images(tags,{active},'e'*40,unique),
                         [(4018000000,frontend,'b'*40,stale),(0,backend,'f'*40,previous)])


    def test_registry_distinguishes_docker_index_id_from_platform_config(self):
        import hashlib
        audit = self.load_audit()
        config = 'sha256:'+'a'*64
        platform_data = json.dumps({'config':{'digest':config}}).encode()
        platform = 'sha256:'+hashlib.sha256(platform_data).hexdigest()
        index_data = json.dumps({'manifests':[{'digest':platform,'platform':{'os':'linux','architecture':'amd64'}}]}).encode()
        index = 'sha256:'+hashlib.sha256(index_data).hexdigest()
        def reply(body, digest=None):
            stream = io.BytesIO(body)
            stream.headers = {'Docker-Content-Digest':digest} if digest else {}
            return stream
        def run(body):
            responses = [reply(b'{"token":"public-token"}'),reply(index_data,index),reply(body,platform)]
            with patch.object(audit,'ONLY_IMAGE',index), patch.object(audit,'ONLY_AMD64_MANIFEST',platform), \
                 patch.object(audit.urllib.request,'build_opener',return_value=SimpleNamespace(
                     open=lambda *a, **kw:responses.pop(0))):
                return audit.registry_config(audit.ONLY_RELEASE,verify_index=True)
        self.assertNotEqual(index,config)
        self.assertEqual(run(platform_data),config)
        with self.assertRaises(ValueError):
            run(platform_data+b' ')


    def test_render_stops_after_history_and_never_captures_or_deploys(self):
        out = MODULE.render('prepare-auto',SHA,'PRODUCTION_CAPTURE_FORBIDDEN','b'*64,
                            'print("HISTORICAL_SCOPE_ONLY")',audit_only=True,history_only=True)
        self.assertIn('--reclaim-portal-history',out)
        self.assertIn('exit 78',out)
        self.assertNotIn('PRODUCTION_CAPTURE_FORBIDDEN',out)
        with self.assertRaises(ValueError):
            MODULE.render('prepare-auto',SHA,'x','b'*64,'audit',history_only=True)

    def test_pre_removal_guard_preserves_special_case_and_a_newly_attached_image(self):
        audit = self.load_audit()
        current, newly_attached, valid = ('sha256:' + x * 64 for x in 'aef')
        with tempfile.TemporaryDirectory() as sandbox:
            removed = []
            directory = Path(sandbox)
            rows = [(2, audit.ONLY_REPO, audit.ONLY_RELEASE, audit.ONLY_IMAGE),
                    (1, audit.ONLY_REPO,'7'*40,valid),
                    (0, audit.ONLY_REPO,'8'*40,newly_attached)]
            cmd = lambda args,timeout=12: str(directory) if args[0]=='info' else (
                valid if args[:2]==['image','inspect'] else (
                removed.append(tuple(args)) if args[:2]==['image','rm'] else 'placeholder'))
            with contextlib.redirect_stdout(io.StringIO()), contextlib.ExitStack() as stack:
                stack.enter_context(patch.object(audit, 'APP', directory))
                stack.enter_context(patch.object(audit, 'existing_deployment_lock', contextlib.nullcontext))
                stack.enter_context(patch.object(audit, 'portal_live_images', return_value={current}))
                stack.enter_context(patch.object(audit, 'container_images', side_effect=[
                    {current},{current},{current,newly_attached}]))
                stack.enter_context(patch.object(audit, 'local_tags', return_value=[audit.ONLY_REPO+':'+'7'*40]))
                stack.enter_context(patch.object(audit,'tag_map',return_value={}))
                stack.enter_context(patch.object(audit,'unique_report',return_value={}))
                stack.enter_context(patch.object(audit,'historical_images',return_value=rows))
                stack.enter_context(patch.object(audit,'command',side_effect=cmd))
                audit.reclaim_history('c'*40)
            self.assertEqual(removed,[('image','rm','--no-prune',audit.ONLY_REPO+':'+'7'*40)])

if __name__ == '__main__':
    unittest.main()
