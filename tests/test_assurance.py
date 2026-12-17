import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]


class PackTest(unittest.TestCase):
    def test_preserve(self):
        with tempfile.TemporaryDirectory() as td:
            target = Path(td)
            (target / 'README.md').write_text('mine')
            cmd = [sys.executable, str(BASE/'bootstrap.py'), td]
            subprocess.run(cmd + ['--with', 'assurance'], check=True, capture_output=True)
            script = target/'.agents/skills/independent-review/scripts/review.py'
            self.assertTrue(script.exists())
            script.write_text('custom')
            subprocess.run(cmd, check=True, capture_output=True)
            self.assertEqual(script.read_text(), 'custom')
            self.assertEqual((target/'README.md').read_text(), 'mine')


class ReviewFlow(unittest.TestCase):
    def test_lifecycle(self):
        import json
        import shutil
        if not shutil.which('evidence-harness'):
            self.skipTest('install ai-sdlc-harness==1.2.0 for integration')
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)/'repo'
            root.mkdir()

            def call(*args, fail=False):
                r = subprocess.run(args, cwd=root, text=True, capture_output=True)
                self.assertEqual(bool(r.returncode), fail, (args,r.stdout,r.stderr))
                return r.stdout+r.stderr

            call('git','init')
            call('git','config','user.email','test@example.invalid')
            call('git','config','user.name','Test')
            call(sys.executable,BASE/'bootstrap.py',root,'--with','engineering','--with','assurance')
            tool = root/'.agents/skills/independent-review/scripts/review.py'
            eh = 'evidence-harness'
            call(eh,'init')
            call(eh,'task','start','Addition')
            task = root/'.harness/tasks/addition'
            (task/'acceptance.md').write_text('add must sum signed integers.')
            (task/'test-contract.md').write_text('Include positive and negative inputs.')
            (task/'evidence.md').write_text('BUILDER_CLAIM')
            call('git','add','.')
            call('git','commit','-qm','base')
            base = call('git','rev-parse','HEAD').strip()
            app = root/'add.py'
            app.write_text('# Binary files and GIT binary patch are allowed inside code.\ndef add(a,b): return abs(a+b)\n')
            (root/'check.py').write_text('from add import add\nassert add(1,2)==3\n')
            call('git','add','.')
            call('git','commit','-qm','bug')
            def review(action,*args,fail=False):
                return call(sys.executable,tool,action,'--task','addition',*args,fail=fail)
            def prepare(*check,fail=False):
                review('prepare','--base',base,'--builder','codex','--check',sys.executable,*check,fail=fail)
                return max((task/'reviews').iterdir())
            reply = Path(td)/'answer.json'
            def submit(obj,fail=True):
                reply.write_text(json.dumps(obj))
                return review('submit','--reply',reply,fail=fail)
            bad = prepare('check.py')
            self.assertNotIn('BUILDER_CLAIM',(bad/'brief.txt').read_text())
            self.assertIn('other reviewer',review('submit','--send','codex',fail=True))
            response = dict(review_id=bad.name,verdict='changes_requested',spec='Signed sums',
                            engineering='Check return value',adversarial='Try -2 + 1',
                            evidence='Positive only',findings=['add.py returns 1 for -2+1 instead of -1'])
            submit({})
            submit(dict(response,review_id='wrong'))
            submit(dict(response,evidence=''))
            submit(dict(response,verdict='no_findings'))
            self.assertIn('changes_requested',submit(response))
            review('status',fail=True)
            (root/'check.py').write_text('from add import add\nassert add(1,2)==3\nassert add(-2,1)==-1\n')
            call('git','commit','-qam','counterexample')
            failed = prepare('check.py',fail=True)
            self.assertIn('AssertionError',(failed/'check.log').read_text())
            original = (failed/'result.json').read_bytes()
            clean_reply = dict(response,review_id=failed.name,verdict='no_findings',findings=[])
            self.assertIn('Check failed or log changed', submit(clean_reply))
            self.assertFalse((failed/'response.json').exists())
            self.assertEqual((failed/'result.json').read_bytes(), original)
            self.assertEqual(json.loads(original)['verdict'], 'pending')
            app.write_text('def add(a,b): return a+b\n')
            call('git','commit','-qam','fix')
            good = prepare('check.py')
            clean = dict(response,review_id=good.name,verdict='no_findings',findings=[],
                         evidence='Includes negative inputs')
            self.assertIn('human assessment',submit(clean,False))
            review('status')
            log = good/'check.log'
            previous = log.read_bytes()
            log.write_text('changed')
            review('status',fail=True)
            log.write_bytes(previous)
            (root/'other').write_text('changed')
            review('status',fail=True)
            call('git','add','other')
            call('git','commit','-qm','another change')
            review('status',fail=True)
            call('git','checkout','--detach','HEAD~1')
            review('status')
            # Exercise the installed send path with a synthetic CLI. Replace only
            # ELF discovery so the test fixture can be a Python executable.
            live = prepare('check.py')
            self.assertIn('auth-file',review('submit','--send','claude',fail=True))
            exe = Path(td)/'claude'
            exe.write_text("""#!/usr/bin/python3
import sys, os, json, re
assert 'CLAUDE_CODE_MESSAGING_TOKEN' not in os.environ
if '--version' in sys.argv:
    print('1.2.3')
    sys.exit()
brief=sys.stdin.read()
assert 'BUILDER_CLAIM' not in brief
rid=re.search('"review_id":"(.*?)"',brief)[1]
obj=dict(review_id=rid,verdict='no_findings',spec='fixture',engineering='fixture',
         adversarial='fixture',evidence='fixture',findings=[])
print(json.dumps(dict(structured_output=obj)))
""")
            exe.chmod(0o700)
            auth=Path(td)/'.credentials.json'
            auth.write_text('synthetic')
            auth.chmod(0o600)
            driver="""import sys,os,runpy
from pathlib import Path
tool,exe,auth=sys.argv[1:]
os.environ['CLAUDE_CODE_MESSAGING_TOKEN']='synthetic'
mod=runpy.run_path(tool)
mod['L3']['prepare'].__globals__['binary']=lambda *args:Path(exe)
sys.argv=[tool,'submit','--task','addition','--send','claude','--auth-file',auth]
mod['main']()
"""
            call(sys.executable,'-c',driver,tool,exe,auth)
            self.assertEqual(json.loads((live/'provider.json').read_text())['boundary'],'L3')
            review('status')
            (task/'acceptance.md').write_text('Changed requirements')
            self.assertIn('stale',review('status',fail=True))


class ControllerTest(unittest.TestCase):
    scripts = BASE/'extras/skills/independent-review/scripts'

    def test_duplicate_verdict(self):
        import runpy
        controller = runpy.run_path(str(self.scripts/'review.py'))
        with tempfile.TemporaryDirectory() as td:
            path = Path(td)/'verdict.json'
            path.write_text('{"verdict":"inconclusive","verdict":"no_findings"}')
            with self.assertRaisesRegex(ValueError,'Duplicate'):
                controller['read'](path)

    def test_no_executed_tests(self):
        with tempfile.TemporaryDirectory() as td:
            tests = Path(td)/'tests'
            tests.mkdir()
            cmd = [sys.executable, self.scripts/'check_suite.py']
            for src in ('', 'import unittest\n@unittest.skip("skip")\nclass T(unittest.TestCase):\n def test_a(self): pass\n'):
                if src:
                    (tests/'test_example.py').write_text(src)
                result = subprocess.run(cmd, cwd=td, capture_output=True, text=True)
                self.assertIn('No completed tests', result.stderr)
                self.assertNotEqual(result.returncode,0)

    def test_provider_contracts(self):
        from unittest.mock import patch
        import runpy
        dispatch = runpy.run_path(str(self.scripts/'review.py'))['dispatch']
        def fake(args, **kwargs):
            self.assertEqual(kwargs['input'], b'blind brief')
            self.assertNotEqual(Path(kwargs['cwd']), Path.cwd())
            if args[0]=='claude':
                self.assertEqual(args[args.index('--tools')+1], '')
                self.assertIn('--no-session-persistence',args)
                self.assertIn('--safe-mode',args)
                return subprocess.CompletedProcess(args,0,b'{"structured_output":{},"session_id":"x"}',b'')
            else:
                self.assertIn('--ephemeral',args)
                self.assertIn('--ignore-user-config',args)
                self.assertIn('hooks',args)
                self.assertEqual(args[args.index('--sandbox')+1], 'read-only')
                Path(args[args.index('-o')+1]).write_text('{}')
            return subprocess.CompletedProcess(args,0,b'{}',b'')
        with patch('subprocess.run',side_effect=fake):
            for name in ('claude','codex'):
                self.assertEqual(dispatch(name,b'blind brief',10,transport=subprocess.run,schema={"type":"object","properties":{}}),'{}')
