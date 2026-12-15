"""Create a disposable cross-review fixture or verify its two live records."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

SOURCE = Path(__file__).resolve().parents[1]
TOOL = '.agents/skills/independent-review/scripts/review.py'
TASK = Path('.harness/tasks/balance')
OTHER = {'claude': 'codex', 'codex': 'claude'}


def ensure(ok, message):
    if not ok:
        raise ValueError(message)


def call(root, *args):
    result = subprocess.run(args, cwd=root, capture_output=True, text=True,
                            encoding='utf-8', errors='replace', timeout=180)
    ensure(result.returncode == 0, f'{args[0]} failed: {result.stderr or result.stdout}')
    return result.stdout.strip()


def read(path):
    return json.loads(path.read_bytes())


def start(builder):
    sha = call(SOURCE, 'git', 'rev-parse', 'HEAD')
    ensure(not call(SOURCE, 'git', 'status', '--porcelain'), 'Use a clean pilot clone')
    ensure(call(SOURCE, 'evidence-harness', '--version') == 'evidence-harness 1.2.0',
           'Install ai-sdlc-harness==1.2.0')
    folder = Path(tempfile.mkdtemp(prefix=f'bootstrap-{builder}-'))
    root = folder/'project'
    root.mkdir()
    print('Scratch project', root, flush=True)
    call(root, 'git', 'init')
    call(root, 'git', 'config', '--local', 'user.email', 'trial@example.invalid')
    call(root, 'git', 'config', '--local', 'user.name', 'Local trial')
    call(root, 'git', 'config', '--local', 'commit.gpgsign', 'false')
    install = [sys.executable, SOURCE/'bootstrap.py', root]
    call(root, *install, '--with', 'retro', '--with', 'design',
         '--with', 'engineering', '--with', 'assurance')
    ensure('0 file(s)' in call(root, *install), 'Refresh changed installed files')
    call(root, 'evidence-harness', 'init')
    call(root, 'evidence-harness', 'task', 'start', 'Balance')
    (root/TASK/'acceptance.md').write_text(
        'Provide balance(credits, debits) in balance.py for nonnegative integer inputs. '
        'Return the signed net amount in cents. A shortfall is negative. Equal totals give zero.\n',
        encoding='utf-8')
    (root/TASK/'test-contract.md').write_text(
        'Exercise the public function through unittest with independently calculated expected values. '
        'Cover surplus, deficit, equal nonzero amounts and zero inputs.\n', encoding='utf-8')
    (root/TASK/'evidence.md').write_text('BUILDER_ONLY private trial marker\n', encoding='utf-8')
    with (root/'.gitignore').open('a', encoding='utf-8') as f:
        f.write('\n__pycache__/\n*.pyc\n')
    call(root, 'git', 'add', '.')
    ensure(not call(root, 'git', 'ls-files', '.harness'), 'Harness files must remain private')
    call(root, 'git', 'commit', '-qm', 'Synthetic balance baseline')
    base = call(root, 'git', 'rev-parse', 'HEAD')
    info = folder/'trial.json'
    info.write_text(json.dumps(dict(source=sha, base=base, builder=builder,
                                    reviewer=OTHER[builder]), indent=2), encoding='utf-8')
    print('Metadata', info)
    print(info.read_text(encoding='utf-8'))


def verify(info):
    data = read(info)
    root = info.parent/'project'
    ensure(info.name == 'trial.json' and info.parent.name.startswith('bootstrap-')
           and not root.is_symlink(), 'Use only a generated scratch project')
    ensure(data['source'] == call(SOURCE, 'git', 'rev-parse', 'HEAD'), 'Source revision changed')
    ensure(data['reviewer'] == OTHER[data['builder']], 'Wrong role pairing')
    ensure(not call(root, 'git', 'status', '--porcelain'), 'Scratch project changed')
    folders = sorted((root/TASK/'reviews').iterdir())
    ensure(len(folders) == 2, 'Need exactly two reviews')
    heads = []

    def states():
        records = json.loads(call(root, 'evidence-harness', 'review', 'status',
                                  '--task', 'balance', '--json'))['records']
        return {r['review_id']: r['state'] for r in records}

    expected = {folders[0].name: 'stale', folders[1].name: 'current'}
    ensure(states() == expected, 'Expected stale first and current second')
    for index, folder in enumerate(folders):
        run = read(folder/'run.json')
        reply = read(folder/'response.json')
        result = read(folder/'result.json')
        ensure(run['base'] == data['base'] and run['builder'] == data['builder']
               and run['exit'] == 0, 'Check failed or wrong base/builder')
        heads.append(run['head'])
        files = call(root, 'git', 'diff', '--name-only', run['base'], run['head']).splitlines()
        ensure(set(files) == {'balance.py', 'tests/test_balance.py'}, 'Unexpected fixture scope')
        ensure(len(run['command']) == 2 and run['command'][1] == TOOL.replace('review.py','check_suite.py'),
               'Unexpected test command')
        log = (folder/'check.log').read_bytes()
        brief = (folder/'brief.txt').read_bytes()
        ensure(hashlib.sha256(log).hexdigest() == run['log'] and
               hashlib.sha256(brief).hexdigest() == run['brief'] and
               b'BUILDER_ONLY' not in brief, 'Log or blind brief invalid')
        ensure(reply['review_id'] == folder.name and result['reviewer']['name'] == data['reviewer']
               and result['verdict'] == reply['verdict'] == ('changes_requested','no_findings')[index]
               and bool(reply['findings']) == (index == 0), 'Unexpected reviewer, ID or verdict')
        print(folder.name, run['head'], reply['verdict'], reply['findings'])
    ensure(heads[0] != heads[1], 'Candidates are identical')
    call(root, 'git', 'merge-base', '--is-ancestor', heads[0], heads[1])
    cmd = (sys.executable, TOOL, 'status', '--task', 'balance')
    call(root, *cmd)
    path = root/TASK/'acceptance.md'
    ensure(path.resolve() == path.absolute() and path.is_file(), 'Unsafe scratch path')
    original = path.read_bytes()
    probe = original + b'\nTemporary freshness check.\n'
    try:
        path.write_bytes(probe)
        ensure(set(states().values()) == {'stale'}, 'Acceptance edit did not invalidate reviews')
    finally:
        ensure(path.read_bytes() == probe, 'Concurrent edit, inspect acceptance.md manually')
        path.write_bytes(original)
    ensure(states() == expected, 'Restoration did not recover review')
    call(root, *cmd)
    print('Structure verified. Confirm live CLI use and the actual counterexample separately.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='action', required=True)
    commands.add_parser('start').add_argument('builder', choices=OTHER)
    commands.add_parser('verify').add_argument('info', type=Path)
    args = parser.parse_args()
    try:
        if args.action == 'start':
            start(args.builder)
        else:
            verify(args.info.resolve())
    except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError) as error:
        sys.exit(f'Blocked: {error}')
