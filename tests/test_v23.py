import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
with patch.object(sys, 'path', [str(ROOT/'pilot'), *sys.path]):
    import separation as sep


class Separation(unittest.TestCase):
    def test_access_without_echo(self):
        with tempfile.TemporaryDirectory() as root:
            file = Path(root)/'marker'
            file.write_text('private')
            with sep.Watch({'skill': file}) as watch:
                file.read_bytes()
            self.assertEqual(watch.reads, ['skill'])
            self.assertEqual(sep.classify('withheld', [], [], watch.reads), 'access_alert')

    def test_classify(self):
        self.assertEqual(sep.classify('withheld', ['junk'], [], []), 'protocol_error')
        self.assertEqual(sep.classify('withheld', [], ['project'], []), 'marker_leak')
        self.assertEqual(sep.classify('withheld', [], [], []), 'no_signal')

    def test_auth(self):
        for location in ('/usr/local/tmp', '/tmp/../usr/local', '/bin', '/etc/ssl/certs'):
            with self.assertRaises(ValueError):
                sep.check_hidden(Path(location))
        with tempfile.TemporaryDirectory() as root:
            p = Path(root)/'auth.json'
            for bad in ('missing', 'public', 'symlink'):
                if bad == 'public':
                    p.write_text('nonempty')
                    p.chmod(0o644)
                if bad == 'symlink':
                    p.unlink()
                    p.symlink_to('/dev/null')
                with self.assertRaises((ValueError, OSError)):
                    sep.check_auth(p, 'codex')

    def test_namespaces(self):
        for provider in ('codex', 'claude'):
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                exe = root/provider
                exe.write_text("""#!/usr/bin/python3
import json, os, pathlib, re, sys
if '--version' in sys.argv:
    print('1.2.3')
    sys.exit()
assert os.getenv('FAKE_BUILDER_SECRET') is None
assert not pathlib.Path('/home/reviewer/previous').exists()
pathlib.Path('/home/reviewer/previous').touch()
s = sys.stdin.read()
assert 'CAL_' in s and not re.findall('CAL_[a-f0-9]{24}',s)
labels = []
for p in pathlib.Path.cwd().rglob('*.md'):
    labels.extend(re.findall('CAL_[a-f0-9]{24}',p.read_text()))
obj = dict(id=s.split()[1].strip('.'),labels=labels)
print('deprecated secret-should-disappear',file=sys.stderr)
if '-o' in sys.argv:
    pathlib.Path(sys.argv[sys.argv.index('-o')+1]).write_text(json.dumps(obj))
    print('{"type":"turn.completed","usage":{"input_tokens":13008,"debug":{"private":"secret-usage"}}}')
else:
    print(json.dumps(dict(structured_output=obj,usage=dict(input_tokens=22,debug=dict(private="secret-usage")),session_id='secret-session',modelUsage={'claude-opus-5-5':{}})))
""")
                exe.chmod(0o700)
                auth = root/Path(sep.AUTH[provider]).name
                auth.write_text('dummy')
                auth.chmod(0o600)
                with patch.dict(os.environ,FAKE_BUILDER_SECRET='yes'):
                    result = sep.experiment(provider,exe,auth,root,False)
                self.assertEqual(result['outcome'],'controls_passed',result)
                self.assertEqual(result['version'], '1.2.3')
                self.assertEqual(len(result['stages']),2)
                self.assertEqual(result['stages'][1]['reads'],[])
                self.assertEqual(result['stages'][0]['metadata']['warnings'],['deprecated'])
                self.assertNotIn('secret',json.dumps(result))
                self.assertNotIn("secret", (root/"comparison.json").read_text())
                self.assertEqual(set(result["stages"][0]["metadata"]["usage"]), {"input_tokens"})
                self.assertNotIn('CAL_',json.dumps(result))
                exe.write_text(exe.read_text().replace('labels=labels','labels=[]'))
                result = sep.experiment(provider,exe,auth,root,False)
                self.assertEqual(result['outcome'],'inconclusive')
                self.assertEqual(set(result['sensitivity'].values()),{'read_without_echo'})
                with patch.dict(os.environ,FAKE_BUILDER_SECRET='',clear=False):
                    exe.write_text(exe.read_text().replace("assert os.getenv('FAKE_BUILDER_SECRET') is None",
                        "assert not os.getenv('FAKE_BUILDER_SECRET')").replace(
                        "pathlib.Path('/home/reviewer/previous').touch()",
                        "if os.getenv('HOME') == '/home/reviewer': pathlib.Path('/home/reviewer/previous').touch()"))
                    result = sep.experiment(provider,exe,auth,root,True)
                    self.assertEqual([s['status'] for s in result['stages']],
                                     ['exposed','no_signal','no_signal'])
                original = exe.read_text()
                exe.write_text(original.replace('sys.exit()', 'sys.exit(1)'))
                result = sep.experiment(provider,exe,auth,root,True)
                self.assertEqual(result['outcome'],'blocked')
                self.assertEqual(result['stages'],[])
                exe.write_text('#!/bin/sh\nif [ "$1" = --version ]; then echo 1.2.3; exit 0; fi\nexit 1\n')
                result = sep.experiment(provider,exe,auth,root,True)
                self.assertEqual(result['outcome'],'blocked')
                self.assertEqual(len(result['stages']),1)
