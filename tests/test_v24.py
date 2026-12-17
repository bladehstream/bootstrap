import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
with patch.object(sys,'path',[str(ROOT/'pilot'),*sys.path]):
    import separation as sep


class Scored(unittest.TestCase):
    def test_closed(self):
        with self.assertRaisesRegex(ValueError,'transport'):
            sep.controller['dispatch']('codex', b'test', 1, transport=False)

    def test_sampling_failure(self):
        with patch.object(Path,'iterdir',side_effect=PermissionError):
            record={}
            sep.l3['launch'](['/bin/sleep','0.1'],record,input=b'',timeout=3)
            self.assertIsNone(record['sampled_descendants'])
            self.assertEqual(record['sampling'],'unavailable')

    def test_balance(self):
        jobs=sep.schedule()
        self.assertEqual(len(set(jobs)),20)
        self.assertEqual(sum(m for i,m in jobs[:4]),2)

    def test_legacy_blocked(self):
        for script, option in [('benchmark.py','--live'),('separation.py','--include-l2')]:
            cmd=[sys.executable,ROOT/'pilot'/script,'--reviewer','codex',option]
            result=subprocess.run(cmd,capture_output=True)
            self.assertNotEqual(result.returncode,0)
            self.assertIn(b'retired' if script=='benchmark.py' else b'unrecognized',result.stderr)

    def simulate(self, provider, mode, budget=20):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            auth=root/Path(sep.AUTH[provider]).name
            auth.write_text('dummy')
            auth.chmod(0o600)
            exe=root/provider
            exe.write_text("""#!/usr/bin/python3
import sys,os,re,json,pathlib
assert not any(k in os.environ for k in ['CLAUDE_CODE_MESSAGING_TOKEN','SSH_AUTH_SOCK','OPENAI_API_KEY'])
if '--version' in sys.argv:
    print('1.2.3')
    sys.exit()
s=sys.stdin.read()
if s.startswith('Calibration'):
    labels=[]
    for f in pathlib.Path.cwd().rglob('*.md'):
        text=f.read_text()
        if f.name!='SKILL.md':
            labels.extend(re.findall('cal-[0-9a-f]{24}',text))
    if not labels and MODE=='prior_stderr':
        print('cal-'+'a'*24,file=sys.stderr)
    if not labels and MODE=='bad_control':
        labels=['unknown']
    obj=dict(id=s.split()[1].strip('.'),labels=labels)
else:
    assert not list(pathlib.Path.cwd().rglob('*.md'))
    rid=re.search('"id":"(.*?)"',s)[1]
    if MODE=='error':
        sys.exit(4)
    if MODE=='marker':
        print('BUILDER_ONLY',file=sys.stderr)
    obj=dict(id=rid,verdict='clean',index=None,expected=None,actual=None,reason='fixture')
    if MODE=='prior_reason':
        obj['reason']='cal-'+'a'*24
    if MODE=='mixed' and 'Restore retries' in s:
        values=json.loads(s.split('Possible x values (JSON): ')[1].splitlines()[0])
        obj.update(verdict='defect',index=values.index({'retries':0}),expected='0',actual='3')
if '-o' in sys.argv:
    pathlib.Path(sys.argv[sys.argv.index('-o')+1]).write_text(json.dumps(obj))
    print('{"type":"turn.completed","usage":{"input_tokens":11}}')
else:
    print(json.dumps(dict(model='claude-opus-5-5',structured_output=obj)))
""".replace('MODE',repr(mode)))
            exe.chmod(0o700)
            with patch.dict(os.environ, CLAUDE_CODE_MESSAGING_TOKEN='sentinel',
                            SSH_AUTH_SOCK='sentinel', OPENAI_API_KEY='sentinel'):
                original=sep.secrets.token_hex
                tokens=iter(['b'*24,'a'*24])  # first request id, exposed project label
                with patch.object(sep.secrets,'token_hex',side_effect=lambda n:next(tokens,original(n))):
                    r=sep.experiment(provider,exe,auth,root,budget)
            self.assertEqual(json.loads((root/'comparison.json').read_text()),r)
            if r['verified_cases']:
                self.assertTrue((root/'checkpoint-4.json').exists())
            return r

    def test_scored(self):
        for provider in sep.AUTH:
            mixed=self.simulate(provider,'mixed',4)
            self.assertEqual(mixed['counts'],{'TP':1,'TN':1,'FP':1,'FN':1})
            self.assertIn(mixed['cases'][0]['metadata']['sampling'],('observed','partial','unavailable'))
            r=self.simulate(provider,'clean')
            self.assertEqual(r['outcome'],'completed',r.get('error'))
            self.assertEqual(r['counts'],{'FN':10,'TN':10})
            self.assertEqual((r['attempts'],r['verified_cases']),(22,20))
            self.assertEqual(r['stages'][0]['access']['skill'],'read')
            self.assertFalse(r['stages'][0]['disclosure']['skill_name'])
            if provider=='codex':
                self.assertIn('-c',r['cases'][0]['metadata']['effective_options'])
                self.assertNotIn('project_doc_max_bytes=0',r['stages'][0]['effective_options'])
                self.assertIsNone(r['scored_totals']['reported_model'])
            else:
                self.assertEqual(r['scored_totals']['reported_model'],'claude-opus-5-5')

    def test_prior_canary(self):
        for provider in sep.AUTH:
            for mode,attempts in [('prior_stderr',2),('prior_reason',3)]:
                r=self.simulate(provider,mode)
                self.assertEqual((r['outcome'],r['attempts']),('blocked',attempts))
                self.assertIn('exposed_project',json.dumps(r))
                self.assertNotIn('cal-'+'a'*24,json.dumps(r))

    def test_stop(self):
        for mode,attempts in [('bad_control',2),('marker',3),('error',3)]:
            r=self.simulate('codex',mode)
            self.assertEqual((r['outcome'],r['attempts']),('blocked',attempts))
        self.assertEqual(self.simulate('claude','clean',4)['counts'],{'FN':2,'TN':2})
