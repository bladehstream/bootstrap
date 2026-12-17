import json
import runpy
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
with patch.object(sys,'path',[str(ROOT/'pilot'),*sys.path]):
    bench=runpy.run_path(str(ROOT/'pilot/benchmark.py'))
ctrl=bench['controller']
original_dispatch=ctrl['dispatch']
def simulated(provider,*args,**kw):
    def run(cmd,**options):
        if kw.get('markers'):
            ctrl['plant'](Path(options['cwd']),provider,kw['markers'])
        return subprocess.run(cmd,**options)
    kw['transport']=run
    return original_dispatch(provider,*args,**kw)
ctrl['dispatch']=simulated


class Native(unittest.TestCase):
    def test_missing_structured(self):
        metadata={}
        result=subprocess.CompletedProcess([],0,b'{"result":"Here is the answer","usage":{"output_tokens":197}}',b'')
        with patch('subprocess.run',return_value=result):
            with self.assertRaisesRegex(ValueError,'structured_output'):
                ctrl['dispatch']('claude',b'trial',5,metadata,diagnostic=True)
        self.assertEqual(metadata['usage']['output_tokens'],197)
        self.assertIn('Here is',metadata['diagnostic'])

    def test_both_probes(self):
        for name in ['claude','codex']:
            with tempfile.TemporaryDirectory() as tmp:
                def fake(args,**kw):
                    rid=kw['input'].decode().split('Return id ')[1].split(',')[0]
                    answer=dict(id=rid,verdict='defect',index=0,expected='3',actual='4',reason='probe')
                    if name=='claude':
                        self.assertEqual(json.loads(args[args.index('--json-schema')+1]),bench['WIRE'])
                        output=json.dumps(dict(result='prose',structured_output=answer))
                    else:
                        file=Path(args[args.index('--output-schema')+1])
                        self.assertEqual(json.loads(file.read_bytes()),bench['WIRE'])
                        Path(args[args.index('-o')+1]).write_text(json.dumps(answer))
                        output='{"type":"turn.completed","usage":{"input_tokens":5}}'
                    return subprocess.CompletedProcess(args,0,output.encode(),b'')
                with patch('subprocess.run',side_effect=fake) as proc:
                    bench['probe'](type('Args',(),dict(reviewer=name)),Path(tmp),{'mode':'probe'})
                self.assertEqual(proc.call_count,1)
                record=json.loads((Path(tmp)/'probe.json').read_bytes())
                self.assertTrue(record['passed'])
                self.assertIn('validated_sha256',record['metadata'])
                self.assertFalse(list(Path(tmp).glob('case-*')))

    def test_failure_classes(self):
        for obj,phase in [
            (subprocess.TimeoutExpired(['claude'],2),'timeout'),
            (subprocess.CompletedProcess([],1,b'',b'not logged in'),'authentication'),
            (subprocess.CompletedProcess([],1,b'',b'server unavailable'),'provider'),
            (subprocess.CompletedProcess([],0,b'bad',b''),'envelope'),
            (subprocess.CompletedProcess([],0,b'{"structured_output":{"x":1}}',b''),'schema'),
            (subprocess.CompletedProcess([],0,b'{"result":"secret=abc123"}',b''),'schema')]:
            meta={}
            with patch('subprocess.run',side_effect=[obj]):
                with self.assertRaises(ValueError):
                    ctrl['dispatch']('claude',b'hello',2,meta,diagnostic=True)
            self.assertEqual(meta['phase'],phase)
            self.assertIn('seconds',meta)
            self.assertNotIn('abc123',str(meta))

    def test_retry_and_omit(self):
        import argparse
        from contextlib import redirect_stdout, redirect_stderr
        import io
        for policy in ('stop','omit'):
            args=argparse.Namespace(reviewer='claude',seed=42,live=True,limit=2,on_error='stop')
            manifest=dict(mode='live')
            jobs=[(0,0,True),(0,0,False)]
            with tempfile.TemporaryDirectory() as td, redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                root=Path(td)
                failed=subprocess.CompletedProcess([],0,b'{"result":"plain text","usage":{"output_tokens":197},"total_cost_usd":0.01}',b'')
                with patch('subprocess.run',return_value=failed) as proc:
                    with self.assertRaises(SystemExit) as e:
                        bench['run'](args,manifest,root,jobs)
                    self.assertEqual(e.exception.code,3)
                    self.assertEqual(proc.call_count,1)
                def valid(provider,body,*a,**kw):
                    rid=body.decode().split('"id":"')[1].split('"')[0]
                    return json.dumps(dict(id=rid,verdict='clean',index=None,expected=None,actual=None,reason='ok'))
                args.on_error=policy
                with patch.dict(ctrl,dispatch=valid):
                    if policy=='omit':
                        with self.assertRaises(SystemExit) as e:
                            bench['run'](args,manifest,root,jobs)
                        self.assertEqual(e.exception.code,3)
                    else:
                        bench['run'](args,manifest,root,jobs)
                summary=json.loads((root/'summary.json').read_bytes())
                self.assertEqual(summary['attempts'],3 if policy=='stop' else 2)
                self.assertEqual(summary['failed']['reported_totals'],{'output_tokens':197,'cost_usd':0.01})
                self.assertEqual(summary['omitted'],[0] if policy=='omit' else [])
                if policy=='omit':
                    args.on_error='stop'
                    with patch('subprocess.run',return_value=failed), self.assertRaises(SystemExit):
                        bench['run'](args,manifest,root,jobs)
                    summary=json.loads((root/'summary.json').read_bytes())
                    self.assertEqual(summary['completed'],1)
                    self.assertEqual(summary['attempts'],3)

    def test_probe_rejection_is_private(self):
        def fake(args,**kw):
            rid=kw['input'].decode().split('Return id ')[1].split(',')[0]
            reply=dict(id=rid,verdict='defect',index=0,expected='3',actual='4',reason='secret=abc123'+'x'*500)
            return subprocess.CompletedProcess(args,0,json.dumps(dict(structured_output=reply)).encode(),b'')
        with tempfile.TemporaryDirectory() as td,patch('subprocess.run',side_effect=fake):
            with self.assertRaises(SystemExit):
                bench['probe'](type('Args',(),dict(reviewer='claude')),Path(td),{})
            data=(Path(td)/'probe.json').read_text()
            self.assertNotIn('abc123',data)
            self.assertNotIn('reply',json.loads(data))

    def test_partial_telemetry(self):
        data=b'{"type":"turn.completed","usage":{"output_tokens":42}}\n{"type":'
        meta={}
        with patch('subprocess.run',side_effect=subprocess.TimeoutExpired(['codex'],10,output=data)):
            with self.assertRaisesRegex(ValueError,'timed out'):
                ctrl['dispatch']('codex',b'hello',10,meta)
        self.assertEqual(meta['phase'],'timeout')
        self.assertEqual(meta['usage'],{'output_tokens':42})

    def test_codex_error(self):
        def fake(args,**kw):
            Path(args[args.index('-o')+1]).write_text('{}')
            return subprocess.CompletedProcess(args,0,b'{"type":"error"}',b'')
        with patch('subprocess.run',side_effect=fake):
            with self.assertRaisesRegex(ValueError,'Provider execution failed'):
                ctrl['dispatch']('codex',b'test',5,schema=ctrl['object_schema']())

    def test_metadata_limits(self):
        meta={}
        data=json.dumps(dict(result='bad',session_id='secret='+'x'*500,model='secret=123',
                             usage=dict(output_tokens=197,input_tokens='abc123',other='abc123'),
                             total_cost_usd='abc123')).encode()
        with patch('subprocess.run',return_value=subprocess.CompletedProcess([],0,data,b'')):
            with self.assertRaises(ValueError):
                ctrl['dispatch']('claude',b'trial',10,meta,diagnostic=True)
        self.assertEqual(meta['usage'],{'output_tokens':197})
        self.assertIsNone(meta['model'])
        self.assertIsNone(meta['session'])
        self.assertIsNone(meta['cost_usd'])

    def test_timeout_preview(self):
        meta={}
        with patch('subprocess.run',side_effect=subprocess.TimeoutExpired(['codex'],2,output=b'partial answer')):
            with self.assertRaises(ValueError):
                ctrl['dispatch']('codex',b'trial',2,meta,diagnostic=True)
        self.assertEqual(meta['diagnostic'],'partial answer')

    def test_cli_banner(self):
        self.assertEqual(bench['version']('secret=abc123\n2.1.348 (Claude Code)','claude'), '2.1.348')
        self.assertEqual(bench['version']('codex-cli 0.177.4','codex'), '0.177.4')
        self.assertRaises(ValueError,bench['version'],'secret=abc123','claude')
        self.assertEqual(bench['version']('other 3.2.1\ncodex-cli 0.177.4-alpha.1','codex'),'0.177.4-alpha.1')
        self.assertRaises(ValueError,bench['version'],'codex-cli 1.2.3\ncodex-cli 2.0.0','codex')
