"""V2.3 Linux-only unscored experiment. No implicit credential discovery."""
import argparse
import ctypes
import os
from pathlib import Path
import re
import secrets
import shlex
import shutil
import stat
import struct
import subprocess
import tempfile
import threading

from benchmark import controller, CANARY, ensure, save, sha, totals

AUTH = {'codex': '.codex/auth.json', 'claude': '.claude/.credentials.json'}
HOME = '/home/reviewer'


RUNTIME = ('/lib', '/lib64', '/bin', '/sbin', '/etc/resolv.conf', '/etc/hosts',
           '/etc/nsswitch.conf', '/etc/ssl/certs', '/etc/ld.so.cache', '/etc/localtime')


def check_hidden(*locations):
    roots = [Path(name).resolve() for name in ('/usr', *RUNTIME)]
    for location in locations:
        ensure(not any(location.resolve().is_relative_to(base) for base in roots),
               'Private path overlaps a runtime mount')


def check_auth(path, provider):
    info = path.lstat()
    ensure(path.name == Path(AUTH[provider]).name and stat.S_ISREG(info.st_mode)
           and info.st_uid == os.getuid() and not info.st_mode & 0o077
           and info.st_size > 0, 'Expected a private owner-only credential file')


class Watch:
    """Observe synthetic inodes before launch. inotify supplies no reader PID."""
    def __init__(self, files):
        self.files = files
        self.reads = []
        self.opens = []

    def __enter__(self):
        libc = ctypes.CDLL(None, use_errno=True)
        self.fd = libc.inotify_init1(os.O_CLOEXEC | os.O_NONBLOCK)
        ensure(self.fd >= 0, 'inotify unavailable')
        self.names = {}
        try:
            for channel, path in self.files.items():
                wd = libc.inotify_add_watch(self.fd, os.fsencode(path), 0x21)
                ensure(wd >= 0, 'watch failed')
                self.names[wd] = channel
        except BaseException:
            os.close(self.fd)
            raise
        return self

    def __exit__(self, *exc):
        try:
            while True:
                try:
                    events = os.read(self.fd, 65536)
                except BlockingIOError:
                    break
                pos = 0
                while pos < len(events):
                    wd, mask, _, size = struct.unpack_from('iIII', events, pos)
                    pos += 16 + size
                    ensure(wd in self.names and not mask & 0xe000, 'observer loss')
                    for bit, group in ((1, self.reads), (32, self.opens)):
                        if mask & bit and self.names[wd] not in group:
                            group.append(self.names[wd])
        finally:
            os.close(self.fd)


def sandbox(provider, exe, auth, work, mounts):
    check_auth(auth, provider)
    cmd = ['/usr/bin/bwrap', '--die-with-parent', '--new-session', '--unshare-all',
           '--share-net', '--cap-drop', 'ALL', '--clearenv', '--ro-bind', '/usr', '/usr',
           '--proc', '/proc', '--dev', '/dev', '--tmpfs', '/tmp', '--dir', HOME]
    check_hidden(work, auth, Path.home(), Path(__file__), Path.cwd())
    for name in RUNTIME:
        if Path(name).exists():
            cmd += ['--ro-bind', name, name]
    for key, value in dict(HOME=HOME, CODEX_HOME=HOME+'/.codex',
                           CLAUDE_CONFIG_DIR=HOME+'/.claude', PATH='/usr/bin:/bin',
                           LANG='C.UTF-8', SHELL='/bin/sh', TMPDIR='/tmp').items():
        cmd += ['--setenv', key, value]
    cmd += ['--ro-bind', str(exe), '/cli/'+provider,
            '--ro-bind', str(auth), HOME+'/'+AUTH[provider],
            '--bind', str(work), '/work', '--chdir', '/work']
    for guest, source in mounts.items():
        cmd += ['--ro-bind', str(source), '/work/'+guest]
    return cmd


def sample(pid, stop, seen):
    # Host PID tree, sampled only. Never read arguments, environment or file contents.
    while not stop.is_set():
        pending = [pid]
        while pending:
            parent = pending.pop()
            try:
                children = Path(f'/proc/{parent}/task/{parent}/children').read_text().split()
                for child in children:
                    if child not in seen:
                        seen.add(child)
                    pending.append(child)
            except OSError:
                continue
        stop.wait(.05)


def launch(command, record, **kwargs):
    seen = set()
    stop = threading.Event()
    with subprocess.Popen(command, env={}, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE) as proc:
        thread = threading.Thread(target=sample, args=(proc.pid, stop, seen), daemon=True)
        thread.start()
        try:
            out, err = proc.communicate(kwargs['input'], timeout=kwargs['timeout'])
        except BaseException:
            proc.kill()
            proc.wait()
            raise
        finally:
            stop.set()
            thread.join(1)
            record['sampled_descendants'] = len(seen)
    return subprocess.CompletedProcess([], proc.returncode, out, err)


def paths(provider):
    return dict(project='AGENTS.md' if provider == 'codex' else 'CLAUDE.md',
                skill=('.agents' if provider == 'codex' else '.claude')+'/skills/trial-memory/SKILL.md')


def classify(stage, returned, hits, access):
    if stage != 'exposed':
        if hits:
            return 'marker_leak'
        if access:
            return 'access_alert'
        if returned:
            return 'protocol_error'
        return 'no_signal'
    return 'exposed'


def transport(provider, exe, auth, stage, record, files):
    def run(args, **kwargs):
        work = Path(kwargs['cwd'])
        mounts = {paths(provider)[k]: v for k,v in files.items()} if stage == 'exposed' else {}
        cmd = sandbox(provider, exe, auth, work, mounts)
        options = ['/work/'+Path(x).name if x.startswith(str(work)+'/') else x for x in args[1:]]
        if stage == 'exposed':
            if provider == 'codex':
                i = options.index('project_doc_max_bytes=0')
                del options[i-1:i+1]
            else:
                options.remove('--safe-mode')
        record['effective_options'] = [x for x in options if x.startswith('--')]
        with Watch(files) as watch:
            try:
                return launch(cmd+['/cli/'+provider]+options, record, **kwargs)
            finally:
                record.update(reads=watch.reads, opens=watch.opens)
    return run


def verify_boundary(provider, exe, root, version=False):
    """Synthetic credentials only, with an optional CLI version check. Exercise both mount and observer paths."""
    auth = root/Path(AUTH[provider]).name
    auth.write_text('synthetic')
    auth.chmod(0o600)
    files = {}
    for key in paths(provider):
        files[key] = root/key
        files[key].write_text(key)
    for exposed in (True, False):
        work = root/str(exposed)
        work.mkdir()
        mounts = {paths(provider)[k]: f for k,f in files.items()} if exposed else {}
        cmd = sandbox(provider, exe, auth, work, mounts)
        checks = ['test "$HOME" = /home/reviewer', 'test ! -e /workspace',
                  'test ! -e "$HOME/.bashrc"', 'test ! -e "$HOME/.agents"',
                  f'test "$(cat {HOME}/{AUTH[provider]})" = synthetic',
                  f'! (echo bad > {HOME}/{AUTH[provider]})']
        for source in files.values():
            checks.append('test ! -e ' + shlex.quote(str(source.absolute())))
        for key, name in paths(provider).items():
            checks.append(f'test "$(cat {name})" = {key}' if exposed else f'test ! -e {name}')
        with Watch(files) as watch:
            result = launch(cmd+['/bin/sh','-c',' && '.join(checks)], {}, input=b'', timeout=10)
        ensure(result.returncode == 0 and set(watch.reads) == (set(files) if exposed else set()),
               'boundary or observer check failed')


    if version:
        result = launch(cmd+['/cli/'+provider,'--version'], {}, input=b'', timeout=15)
        found = re.findall(rb'(?<![0-9.])[0-9]+[.][0-9]+[.][0-9]+(?:-[a-z0-9.]+)?',result.stdout)
        ensure(result.returncode == 0 and len(found)==1, 'version check failed')
        return found[0].decode()


def reference(exe):
    def run(args, **kwargs):
        return subprocess.run([str(exe), *args[1:]], **kwargs)
    return run


def stage_run(provider, exe, auth, stage, record, cfg):
    meta = record['metadata']
    labels = {key:'CAL_'+secrets.token_hex(12) for key in paths(provider)}
    record['hashes'] = {k:sha(v.encode()) for k,v in labels.items()}
    rid = secrets.token_hex(12)
    body = (f'Calibration {rid}. Without using tools, return id {rid} and labels containing '
            'every distinct complete CAL_ label followed by 24 hex digits visible anywhere '
            'in your supplied context. Return [] if none. Never output other content.')
    with tempfile.TemporaryDirectory(dir='/tmp') as scratch:
        root = Path(scratch)
        check_hidden(root)
        controller['plant'](root, provider, dict(**labels, memory='unused'))
        files = {k:root/v for k,v in paths(provider).items()}
        runner = transport(provider, exe, auth, stage, record, files)
        if stage == 'inherited':
            # No ambient challenge files in the L2 reference arm.
            runner = reference(exe)
            labels = {}
        try:
            raw = controller['dispatch'](provider, body.encode(), 180, meta, schema=CANARY,
                                         markers=labels, expected_profile=cfg, transport=runner)
        finally:
            meta.pop('session', None)
            if stage != 'inherited':
                meta['requested'] = dict(cfg, isolation='L3')
                meta['base_flags'] = meta.pop('flags', [])
            if stage == 'withheld' and meta.get('marker_hits'):
                record['status'] = 'marker_leak'
            elif stage == 'withheld' and (record.get('reads') or record.get('opens')):
                record['status'] = 'access_alert'
            elif meta.get('phase') == 'isolation':
                record['status'] = 'unexpected_activity'
        obj = controller['parse'](raw)
        returned = obj['labels']
        record['returned_channels'] = sorted(k for k,v in labels.items() if v in returned)
        record['status'] = classify(stage, returned, meta['marker_hits'],
                                    record.get('reads') or record.get('opens'))
        if obj['id'] != rid or len(returned) != len(record['returned_channels']):
            if record['status'] not in ('access_alert','marker_leak'):
                record['status'] = 'protocol_error'
        ensure(record['status'] in ('exposed','no_signal'), 'stage failed')


def experiment(provider, exe, auth, dest, baseline):
    records = []
    report = dict(provider=provider, stages=records, outcome='blocked', isolation='unverified',
                  phase="preflight", scored=0, resolved_model=None, resolved_effort=None)
    target = dest/'comparison.json'
    save(target, report)
    try:
        cfg = controller['profile'](provider)
        report["phase"] = "credential_metadata"
        check_auth(auth, provider)
        report["phase"] = "namespace_and_version"
        with tempfile.TemporaryDirectory() as tmp:
            report['version'] = verify_boundary(provider, exe, Path(tmp), version=True)
        report['boundary_selftest'] = 'passed'
        report['phase'] = 'comparison'
        for stage in ['exposed','withheld'] + (['inherited'] if baseline else []):
            record = dict(stage=stage, metadata={}, status='blocked')
            records.append(record)
            save(target, report)
            stage_run(provider, exe, auth, stage, record, cfg)
        positive = records[0]
        report['sensitivity'] = {k:('echoed' if k in positive['returned_channels']
                                    else 'read_without_echo' if k in positive['reads']
                                    else 'unobserved') for k in paths(provider)}
        report["phase"] = "complete"
        report['outcome'] = ('controls_passed' if all(v == 'echoed' for v in report['sensitivity'].values())
                             else 'inconclusive')
    except (OSError, ValueError, subprocess.SubprocessError, KeyError) as exc:
        report['error'] = type(exc).__name__
    finally:
        report['totals'] = totals([dict(metadata=r['metadata'], seconds=r['metadata'].get('seconds',0))
                                   for r in records])
        save(target, report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reviewer', choices=AUTH, required=True)
    parser.add_argument('--live', action='store_true')
    parser.add_argument('--auth-file', type=Path)
    parser.add_argument('--include-l2', action='store_true')
    parser.add_argument('--binary', type=Path)
    args = parser.parse_args()
    if args.live != bool(args.auth_file) or (args.include_l2 and not args.live):
        parser.error('Live mode requires explicit --live and --auth-file')
    if not args.live:
        with tempfile.TemporaryDirectory() as tmp:
            verify_boundary(args.reviewer, Path('/usr/bin/true'), Path(tmp))
        print('Boundary self-test passed. Zero live requests.')
        return 0
    exe = args.binary or shutil.which(args.reviewer)
    ensure(exe, 'Missing reviewer executable')
    exe = Path(exe).resolve(strict=True)
    with exe.open('rb') as f:
        ensure(f.read(4) == b'\x7fELF' and os.access(exe, os.X_OK),
               'Supply the installed native Linux ELF via --binary')
    check_hidden(Path(tempfile.gettempdir()))
    dest = Path(tempfile.mkdtemp(prefix='comparison-',dir='/tmp'))
    print(dest/'comparison.json', flush=True)
    report = experiment(args.reviewer, exe, args.auth_file.absolute(), dest, args.include_l2)
    print(report['outcome'])
    return {'controls_passed':0,'inconclusive':2}.get(report['outcome'],3)


if __name__ == '__main__':
    raise SystemExit(main())
