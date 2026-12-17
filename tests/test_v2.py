import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT/'extras/skills/independent-review/scripts'


class Verification(unittest.TestCase):
    def test_skipped_application(self):
        with tempfile.TemporaryDirectory() as td:
            tests = Path(td)/'tests'
            tests.mkdir()
            (tests/'test_sample.py').write_text("""import unittest
class App(unittest.TestCase):
    def test_unrelated(self): pass
    @unittest.skip('unavailable')
    def test_balance(self): pass
""")
            r = subprocess.run([sys.executable, SCRIPTS/'check_suite.py',
                                '--require','test_sample.App.test_balance'], cwd=td, capture_output=True)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn(b'test_sample.App.test_balance', r.stdout)

    def test_benchmark_and_resume(self):
        for name in ('claude','codex'):
            cmd = [sys.executable,ROOT/'pilot/benchmark.py','--reviewer',name]
            part = subprocess.run(cmd+['--limit','2'],capture_output=True,text=True)
            self.assertEqual(part.returncode,2)
            dest = Path(part.stdout.splitlines()[0][8:])
            import shutil
            self.addCleanup(shutil.rmtree, dest)
            args = cmd+['--resume',dest]
            subprocess.run(args,check=True,capture_output=True)
            summary=json.loads((dest/'summary.json').read_bytes())
            self.assertEqual(summary['counts'],{'TP':10,'TN':10})
            self.assertEqual(summary['mode'],'offline')
            bad=subprocess.run(args+['--seed','1234'],capture_output=True)
            self.assertNotEqual(bad.returncode,0)

    def test_witness(self):
        import runpy
        from unittest.mock import patch
        with patch.object(sys,'path',[str(ROOT/'pilot'),*sys.path]):
            bench=runpy.run_path(str(ROOT/'pilot/benchmark.py'))
        case=bench['CASES'][0]
        for bug in (True,False):
            _,order,answers,wrong=bench['packet'](case,bug,'a',4)
            def grade(verdict,**kwargs):
                obj=dict(id='a',index=None,actual=None,expected=None,reason='sample',verdict=verdict)
                obj.update(kwargs)
                return bench['score'](obj,'a',case,bug,order,answers,wrong)
            self.assertEqual(grade('clean'),'FN' if bug else 'TN')
            self.assertEqual(grade('defect',index=order.index(1),actual=9,expected=-9),'TP' if bug else 'FP')
            self.assertEqual(grade('defect',index=0,actual=True,expected=True),'unproven' if bug else 'FP')
            self.assertEqual(grade('inconclusive'),'inconclusive')

    def test_contamination_and_telemetry(self):
        import runpy
        from unittest.mock import patch
        c=runpy.run_path(str(SCRIPTS/'review.py'))
        self.assertEqual(c['decode_reply']('```json\n{}\n```'),{})
        for marker in ('NO_RECALL','Braind reports','BUILDER_ONLY',''):
            meta={}
            result=subprocess.CompletedProcess([],0,b'{"structured_output":{},"session_id":"test","usage":{"input_tokens":44}}',marker.encode())
            with patch('subprocess.run',return_value=result):
                if marker:
                    with self.assertRaises(ValueError):
                        c['dispatch']('claude',b'trial',5,meta,transport=subprocess.run,schema={"type":"object","properties":{}})
                else:
                    c['dispatch']('claude',b'trial',5,meta,transport=subprocess.run,schema={"type":"object","properties":{}})
                    self.assertEqual(meta['session'],'test')
                    self.assertEqual(meta['usage']['input_tokens'],44)

    def test_nested_types(self):
        import runpy
        from unittest.mock import patch
        with patch.object(sys,'path',[str(ROOT/'pilot'),*sys.path]):
            same=runpy.run_path(str(ROOT/'pilot/benchmark.py'))['same']
        self.assertFalse(same({'a':False},{'a':0}))
        self.assertFalse(same([{'a':True}],[{'a':1}]))
        self.assertTrue(same({'a':[1],'b':True},{'b':True,'a':[1]}))

    def test_partial_submission(self):
        import runpy
        completed=runpy.run_path(str(ROOT/'pilot/trial.py'))['completed']
        with tempfile.TemporaryDirectory() as td:
            folder=Path(td)
            (folder/'response.json').write_text('{"verdict":"no_findings"}')
            result=folder/'result.json'
            result.write_text('{"verdict":"pending"}')
            self.assertFalse(completed(folder))
            result.write_text('{"verdict":"no_findings"}')
            self.assertTrue(completed(folder))
            (folder/'response.json').unlink()
            with self.assertRaises(ValueError):
                completed(folder)
