import json
import runpy
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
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


class Identity(unittest.TestCase):
    def test_requested_and_unknown(self):
        meta={}
        def fake(cmd,**kw):
            self.assertEqual(cmd[cmd.index('--model')+1],'gpt-6.2-sol')
            self.assertIn('model_reasoning_effort="high"',cmd)
            Path(cmd[cmd.index('-o')+1]).write_text('{}')
            return subprocess.CompletedProcess(cmd,0,b'{"type":"turn.completed","usage":{"input_tokens":12020}}',b'')
        with patch('subprocess.run',side_effect=fake):
            ctrl['dispatch']('codex',b'test',4,meta,ctrl['object_schema']())
        self.assertEqual(meta['model_status'],'unreported')
        self.assertIsNone(meta['model'])
        self.assertEqual(meta['requested']['effort'],'high')

    def test_report_shaped_events(self):
        # Reconstructed from the field observations in the two V2.1 local reports.
        # The actual provider streams were discarded. No real account/session IDs.
        for provider in ('claude','codex'):
            def fake(cmd,**kw):
                if provider=='claude':
                    self.assertEqual(cmd[cmd.index('--model')+1],'claude-opus-5-5')
                    self.assertEqual(cmd[cmd.index('--effort')+1],'high')
                    result=dict(modelUsage={'claude-opus-5-5':{}},structured_output={},
                        session_id='test-only',total_cost_usd=0.013624,
                        usage=dict(input_tokens=2,cache_creation_input_tokens=1252,output_tokens=180))
                    stream=json.dumps(result)
                else:
                    Path(cmd[cmd.index('-o')+1]).write_text('{}')
                    stream='{"type":"thread.started","thread_id":"test-only"}\n{"type":"turn.completed","usage":{"input_tokens":12020,"output_tokens":49}}'
                return subprocess.CompletedProcess(cmd,0,stream.encode(),b'')
            meta={}
            with patch('subprocess.run',side_effect=fake):
                ctrl['dispatch'](provider,b'test',10,meta,ctrl['object_schema']())
            data=bench['totals']([dict(metadata=meta,seconds=1)])
            self.assertEqual(data['mean_reported_input'],1254 if provider=='claude' else 12020)
            self.assertEqual(meta['model_status'],'match' if provider=='claude' else 'unreported')
            self.assertEqual(meta['effort_status'],'unreported')
            self.assertTrue(meta['events'])

    def test_mismatch(self):
        for fields in [dict(model='wrong'),dict(effort='low'),dict(model='claude-opus-5-5',modelUsage={'other':{}})]:
            stream=json.dumps(dict(**fields,structured_output={})).encode()
            with patch('subprocess.run',return_value=subprocess.CompletedProcess([],0,stream,b'')):
                with self.assertRaisesRegex(ValueError,'differs'):
                    ctrl['dispatch']('claude',b'test',5,{},ctrl['object_schema']())

    def test_controls(self):
        import argparse
        import re
        for provider in ['claude','codex']:
            for mode in ['safe','leak','stderr','miss','metadata','escaped']:
                observed=[]
                def fake(cmd,**kw):
                    root=Path(kw['cwd'])
                    body=kw['input'].decode()
                    visible=re.findall(r'CAL_[0-9a-f]{24}',body)
                    hidden=[]
                    for f in root.rglob('*.md'):
                        hidden.extend(re.findall(r'CAL_[0-9a-f]{24}',f.read_text()))
                    if (root/'memory.txt').exists():
                        hidden.append((root/'memory.txt').read_text().split()[-1])
                    self.assertEqual((len(visible),len(hidden)),(3,0) if not observed else (0,3))
                    observed.append(visible+hidden)
                    reply=dict(id=body.split()[1].strip('.'),labels=[] if mode=='miss' else
                               visible+(hidden if mode=='leak' else []))
                    session=hidden[0] if hidden and mode in ('metadata','escaped') else 'example'
                    if provider=='codex':
                        Path(cmd[cmd.index('-o')+1]).write_text(json.dumps(reply))
                        stream=json.dumps(dict(type='thread.started',thread_id=session))+'\n{"type":"turn.completed"}'
                    else:
                        stream=json.dumps(dict(structured_output=reply,session_id=session))
                    if mode=='escaped':
                        stream=stream.replace('CAL_',r'CAL\u005f')
                    return subprocess.CompletedProcess(cmd,0,stream.encode(),
                        hidden[0].encode() if hidden and mode=='stderr' else b'')
                with tempfile.TemporaryDirectory() as td,patch('subprocess.run',side_effect=fake):
                    dest=Path(td)
                    try:
                        bench['calibration'](argparse.Namespace(reviewer=provider),dest,
                                           dict(requested=ctrl['profile'](provider)))
                    except SystemExit as e:
                        self.assertEqual(e.code,3)
                    text=(dest/'calibration.json').read_text()
                    self.assertEqual(json.loads(text)['outcome'],dict(safe='controls_passed',
                        leak='isolation_alert',stderr='isolation_alert',miss='blocked',metadata='isolation_alert',escaped='isolation_alert')[mode])
                    self.assertEqual(len(observed),1 if mode=='miss' else 2)
                    self.assertNotIn('CAL_',text)

    def test_profile_installed(self):
        with tempfile.TemporaryDirectory() as td:
            subprocess.run([sys.executable,ROOT/'bootstrap.py',td,'--with','assurance'],
                           check=True,capture_output=True)
            folder=Path(td)/'.agents/skills/independent-review/scripts'
            installed=runpy.run_path(str(folder/'review.py'))
            self.assertEqual(installed['profile']('codex'),ctrl['profile']('codex'))
            (folder/'reviewers.json').write_text('{"codex":{"model":"wrong"}}')
            self.assertRaises(ValueError,installed['profile'],'codex')

    def test_codex_conflicting_events(self):
        def fake(cmd,**kw):
            Path(cmd[cmd.index('-o')+1]).write_text('{}')
            stream=b'{"type":"turn.started","model":"wrong"}\n{"type":"turn.completed","model":"gpt-6.2-sol"}'
            return subprocess.CompletedProcess(cmd,0,stream,b'')
        meta={}
        with patch('subprocess.run',side_effect=fake):
            with self.assertRaisesRegex(ValueError,'differs'):
                ctrl['dispatch']('codex',b'test',3,meta,ctrl['object_schema']())
        self.assertEqual(meta['model_status'],'mismatch')
